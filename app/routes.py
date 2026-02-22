import io
import csv
from flask import send_file
import sys
import os
from decorators import login_required, role_required
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from decorators import role_required
except ImportError:
    # If that fails, try relative import
    try:
        from ..decorators import role_required
    except ImportError:
        # Last resort: create a dummy decorator
        print("⚠️ Warning: Could not import role_required, using dummy decorator")
        def role_required(role):
            def decorator(f):
                return f
            return decorator
# Add these imports at the top of routes.py
import time
from datetime import datetime, timedelta, timezone
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, g
from functools import wraps
from datetime import datetime, timedelta, timezone
import json

# Import the database module
try:
    from .database import db
    print("✅ Database module imported successfully")
except ImportError:
    print("❌ Error importing database module")
    # Create a dummy db object for fallback
    class DummyDB:
        def execute_query(self, query, params=None):
            print(f"Dummy DB called with: {query[:100]}")
            return []
        def verify_password(self, stored_hash, password):
            # For demo only - remove in production
            return stored_hash == password
        def hash_password(self, password):
            return password
    
    db = DummyDB()

bp = Blueprint('main', __name__, 
               static_folder='app/static',
               static_url_path='/static')

# Helper decorators and functions
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('main.login'))
        
        # Session management with auto-logout
        last_activity = session.get('last_activity')
        if last_activity:
            try:
                last_activity_time = datetime.fromisoformat(last_activity)
                if datetime.now(timezone.utc) - last_activity_time > timedelta(minutes=30):
                    session.clear()
                    flash('Session expired due to inactivity. Please login again.', 'info')
                    return redirect(url_for('main.login'))
            except:
                pass
        
        # Update last activity
        session['last_activity'] = datetime.now(timezone.utc).isoformat()
        return f(*args, **kwargs)
    return decorated_function

def log_activity(user_id, action, module=None, details=None):
    """Log user activity for audit purposes"""
    try:
        details_json = json.dumps(details) if details else None
        
        db.execute_query('''

            INSERT INTO activity_logs (user_id, action, module, details, ip_address, user_agent)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            user_id, 
            action, 
            module, 
            details_json,
            request.remote_addr,
            request.headers.get('User-Agent')
        ))
    except Exception as e:
        print(f"Error logging activity: {e}")

# ==================== BASIC ROUTES ====================
@bp.route('/')
def home():
    return redirect(url_for('main.login'))

# Duplicate dashboard placeholder removed — actual /dashboard route is defined later in this file.

@bp.route('/login', methods=['GET', 'POST'])
def login():
    # If already logged in, redirect to dashboard
    if 'user_id' in session:
        return redirect(url_for('main.dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        remember = request.form.get('remember')
        
        try:
            # Check user exists and is active
            users = db.execute_query('''
                SELECT * FROM users 
                WHERE email = ? AND status = 'Active'
            ''', (email,))
            
            if users and db.verify_password(users[0]['password_hash'], password):
                user = users[0]
                
                # Reset failed attempts
                db.execute_query('''
                    UPDATE users 
                    SET failed_login_attempts = 0, 
                        account_locked_until = NULL,
                        last_login = ?
                    WHERE id = ?
                ''', (datetime.now(timezone.utc), user['id']))
                
                # Get user roles from database
                roles_result = db.execute_query('''
                    SELECT r.name 
                    FROM roles r
                    JOIN user_roles ur ON r.id = ur.role_id
                    WHERE ur.user_id = ?
                ''', (user['id'],))
                
                user_roles = [r['name'] for r in roles_result] if roles_result else []
                
                # Create session
                session['user_id'] = user['id']
                session['username'] = user['name']
                session['email'] = user['email']
                session['user_roles'] = user_roles  # Store roles in session
                session['last_activity'] = datetime.now(timezone.utc).isoformat()
                
                if remember:
                    session.permanent = True
                
                # Log successful login
                log_activity(user['id'], 'User logged in', 'Authentication')
                
                flash(f'Welcome back, {user["name"]}!', 'success')
                return redirect(url_for('main.dashboard'))
            else:
                # Increment failed attempts
                if users:
                    user = users[0]
                    new_attempts = user['failed_login_attempts'] + 1
                    locked_until = None
                    
                    if new_attempts >= 5:
                        locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
                        flash('Account locked for 30 minutes due to multiple failed attempts.', 'danger')
                    
                    db.execute_query('''
                        UPDATE users 
                        SET failed_login_attempts = ?,
                            account_locked_until = ?
                        WHERE id = ?
                    ''', (new_attempts, locked_until, user['id']))
                    
                    log_activity(user['id'], 'Failed login attempt', 'Authentication',
                               {'attempts': new_attempts})
                
                flash('Invalid email or password.', 'danger')
                return render_template('login.html')  # ADD THIS LINE
                
        except Exception as e:
            print(f"Login error: {e}")
            flash('An error occurred during login.', 'danger')
            return render_template('login.html')  # ADD THIS LINE
    
    # GET request - show login form
    return render_template('login.html')

# ==================== LOGOUT ROUTE (only one) ====================
@bp.route('/logout')
def logout():
    """Handle user logout"""
    reason = request.args.get('reason', 'user')
    
    if 'user_id' in session:
        user_id = session['user_id']
        
        if reason == 'timeout':
            log_activity(user_id, 'Auto-logout due to inactivity', 'Authentication')
        else:
            log_activity(user_id, 'User logged out', 'Authentication')
    
    session.clear()
    
    if reason == 'timeout':
        flash('Session expired due to inactivity. Please login again.', 'info')
    else:
        flash('You have been logged out successfully.', 'info')
    
    return redirect(url_for('main.login'))

@bp.route('/dashboard')
@login_required
def dashboard():
    try:
        
        # Get user details
        users = db.execute_query('SELECT * FROM users WHERE id = ?', (session['user_id'],))
        user = users[0] if users else None
        
        # Get user roles
        roles = db.execute_query('''
            SELECT r.name 
            FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        ''', (session['user_id'],))
        
        role_names = [r['name'] for r in roles] if roles else []
        
        # Get dashboard statistics
        stats = {}
        
        try:
            employee_count = db.execute_query("SELECT COUNT(*) as count FROM users WHERE status = 'Active'")
            stats['employee_count'] = employee_count[0]['count'] if employee_count else 0
        except:
            stats['employee_count'] = 0
        
        try:
            company_count = db.execute_query("SELECT COUNT(*) as count FROM companies WHERE status = 'Active'")
            stats['company_count'] = company_count[0]['count'] if company_count else 0
        except:
            stats['company_count'] = 0
        
        try:
            customer_count = db.execute_query("SELECT COUNT(*) as count FROM customers WHERE status = 'Active'")
            stats['customer_count'] = customer_count[0]['count'] if customer_count else 0
        except:
            stats['customer_count'] = 0
        
        try:
            supplier_count = db.execute_query("SELECT COUNT(*) as count FROM suppliers WHERE status = 'Active'")
            stats['supplier_count'] = supplier_count[0]['count'] if supplier_count else 0
        except:
            stats['supplier_count'] = 0
        
        # ========== ADD THESE SALES/PURCHASE STATS ==========
        try:
            sales_count = db.execute_query("SELECT COUNT(*) as count FROM sales_invoices")
            stats['sales_count'] = sales_count[0]['count'] if sales_count else 0
        except:
            stats['sales_count'] = 0
            
        try:
            purchase_count = db.execute_query("SELECT COUNT(*) as count FROM purchase_orders")
            stats['purchase_count'] = purchase_count[0]['count'] if purchase_count else 0
        except:
            stats['purchase_count'] = 0
        # ====================================================
        
        # ========== ADD CHART DATA HERE ==========
        # Get monthly sales data for chart
        try:
            monthly_sales_query = """
                SELECT 
                    FORMAT(invoice_date, 'yyyy-MM') as month,
                    SUM(total_amount) as total
                FROM sales_invoices
                WHERE invoice_date >= DATEADD(month, -6, GETDATE())
                GROUP BY FORMAT(invoice_date, 'yyyy-MM')
                ORDER BY month
            """
            monthly_sales = db.execute_query(monthly_sales_query) or []
            
            # Prepare data for JavaScript
            monthly_labels = []
            monthly_totals = []
            
            for sale in monthly_sales:
                monthly_labels.append(sale['month'])
                monthly_totals.append(float(sale['total'] or 0))
        except Exception as chart_error:
            print(f"Chart data error: {chart_error}")
            monthly_sales = []
            monthly_labels = []
            monthly_totals = []
        # =========================================
        
        # Get recent activities
        try:
            recent_activities = db.execute_query('''
                SELECT TOP 10 al.*, u.name as user_name
                FROM activity_logs al
                JOIN users u ON al.user_id = u.id
                ORDER BY al.created_at DESC
            ''')
        except:
            recent_activities = []

                # Add these NEW stats to your existing stats dictionary:
        try:
            # Daily sales
            daily_sales_result = db.execute_query('''
                SELECT SUM(total_amount) as total
                FROM sales_invoices
                WHERE CAST(invoice_date AS DATE) = CAST(GETDATE() AS DATE)
            ''')
            stats['daily_sales'] = float(daily_sales_result[0]['total'] or 0) if daily_sales_result else 0
            
            # Monthly revenue
            monthly_revenue_result = db.execute_query('''
                SELECT SUM(total_amount) as total
                FROM sales_invoices
                WHERE MONTH(invoice_date) = MONTH(GETDATE())
                AND YEAR(invoice_date) = YEAR(GETDATE())
            ''')
            stats['monthly_revenue'] = float(monthly_revenue_result[0]['total'] or 0) if monthly_revenue_result else 0
            
            # Sales count (already have)
            sales_count = db.execute_query("SELECT COUNT(*) as count FROM sales_invoices")
            stats['sales_count'] = sales_count[0]['count'] if sales_count else 0
            
            # Purchase count (already have)
            purchase_count = db.execute_query("SELECT COUNT(*) as count FROM purchase_orders")
            stats['purchase_count'] = purchase_count[0]['count'] if purchase_count else 0
            
        except:
            stats['daily_sales'] = 0
            stats['monthly_revenue'] = 0
            stats['sales_count'] = 0
            stats['purchase_count'] = 0    
        
        
        # ========== ADD RECENT SALES ==========
        try:
            recent_sales = db.execute_query('''
                SELECT TOP 5 
                    si.invoice_number,
                    c.customer_name,
                    si.invoice_date,
                    si.total_amount,
                    si.status
                FROM sales_invoices si
                LEFT JOIN customers c ON si.customer_id = c.id
                ORDER BY si.created_at DESC
            ''') or []
        except:
            recent_sales = []
        # ======================================
        
        return render_template('dashboard.html',
                             user=user,
                             roles=role_names,
                             stats=stats,
                             recent_activities=recent_activities,
                             # Add these new variables:
                             monthly_labels=monthly_labels,
                             monthly_totals=monthly_totals,
                             recent_sales=recent_sales)
        
         
    except Exception as e:
        print(f"Dashboard error: {e}")
        flash('Error loading dashboard.', 'danger')
        return redirect(url_for('main.login'))
    
# ==================== EMPLOYEE ROUTES ====================
@bp.route('/employees')
@login_required
@role_required(['Owner', 'Admin']) 
def employees():
    try:
        employees = db.execute_query('''
            SELECT u.*, d.department_name,
                   STUFF((SELECT ', ' + r.name 
                          FROM roles r
                          JOIN user_roles ur ON r.id = ur.role_id
                          WHERE ur.user_id = u.id
                          FOR XML PATH('')), 1, 2, '') as roles
            FROM users u
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE u.status = 'Active'
            ORDER BY u.name
        ''')
        
        # --- NEW: Determine if current user can manage roles ---
        user_roles = session.get('user_roles', [])
        can_manage_roles = 'Owner' in user_roles or 'Admin' in user_roles
        # -------------------------------------------------------
        
        return render_template('employees.html',
                               employees=employees,
                               can_manage_roles=can_manage_roles)   # pass flag to template
    except Exception as e:
        print(f"Employees error: {e}")
        flash('Error loading employees.', 'danger')
        return redirect(url_for('main.dashboard'))
@bp.route('/employees/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def add_employee():
    if request.method == 'POST':
        try:
            # Get form data
            employee_id = request.form.get('employee_id', '').strip()
            name = request.form.get('name', '').strip()
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            department_id = request.form.get('department', '').strip()
            designation = request.form.get('designation', '').strip()
            password = request.form.get('password', '').strip()
            confirm_password = request.form.get('confirm_password', '').strip()
            
            # Validate passwords
            departments = db.execute_query("SELECT * FROM departments WHERE status = 'Active' ORDER BY department_name")
            if password != confirm_password:
                flash('Passwords do not match!', 'danger')
                return render_template('employee_form.html', departments=departments)
            
            if len(password) < 8:
                flash('Password must be at least 8 characters long!', 'danger')
                return render_template('employee_form.html', departments=departments)
            
            # Hash password
            password_hash = db.hash_password(password)
            
            # Insert employee
            db.execute_query('''
                INSERT INTO users (employee_id, name, email, phone, department_id, 
                                 designation, status, password_hash, created_by)
                VALUES (?, ?, ?, ?, ?, ?, 'Active', ?, ?)
            ''', (employee_id, name, email, phone, department_id, designation, 
                  password_hash, session['user_id']))
            
            flash('Employee added successfully!', 'success')
            return redirect(url_for('main.employees'))
            
        except Exception as e:
            print(f"Add employee error: {e}")
            flash('Error adding employee. Please try again.', 'danger')
    
    # GET request - load dynamic departments from database
    try:
        departments = db.execute_query("SELECT * FROM departments WHERE status = 'Active' ORDER BY department_name")
        return render_template('employee_form.html', departments=departments)
    except Exception as e:
        print(f"Load departments error: {e}")
        flash('Error loading departments.', 'danger')
        return redirect(url_for('main.employees'))

@bp.route('/employees/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin'])
def view_employee(id):
    try:
        # Get employee details
        employees = db.execute_query('''
            SELECT u.*, d.department_name,
                   STUFF((SELECT ', ' + r.name 
                          FROM roles r
                          JOIN user_roles ur ON r.id = ur.role_id
                          WHERE ur.user_id = u.id
                          FOR XML PATH('')), 1, 2, '') as roles
            FROM users u
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE u.id = ?
        ''', (id,))
        
        if not employees:
            flash('Employee not found!', 'danger')
            return redirect(url_for('main.employees'))
        
        employee = employees[0]
        
        # Log the view action
        log_activity(session['user_id'], f'Viewed employee: {employee["name"]}', 'Employees')
        
        return render_template('employee_view.html', employee=employee)
        
    except Exception as e:
        print(f"View employee error: {e}")
        flash('Error loading employee details.', 'danger')
        return redirect(url_for('main.employees'))

@bp.route('/employees/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def edit_employee(id):

    if request.method == 'POST':
        try:
            # Get form data
            employee_id = request.form.get('employee_id', '').strip()
            name = request.form.get('name', '').strip()
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            department_id = request.form.get('department', '').strip()
            designation = request.form.get('designation', '').strip()
            status = request.form.get('status', 'Active').strip()
            
            # Update employee
            db.execute_query('''
                UPDATE users 
                SET employee_id = ?, name = ?, email = ?, phone = ?,
                    department_id = ?, designation = ?, status = ?
                WHERE id = ?
            ''', (employee_id, name, email, phone, department_id, designation, status, id))
            
            flash('Employee updated successfully!', 'success')
            
            # Log the update action
            log_activity(session['user_id'], f'Updated employee: {name}', 'Employees')
            
            return redirect(url_for('main.employees'))
            
        except Exception as e:
            print(f"Edit employee error: {e}")
            flash('Error updating employee. Please try again.', 'danger')
    
    # GET request - load employee data and dynamic departments
    try:
        employees = db.execute_query('SELECT * FROM users WHERE id = ?', (id,))
        
        if not employees:
            flash('Employee not found!', 'danger')
            return redirect(url_for('main.employees'))
        
        employee = employees[0]
        departments = db.execute_query('SELECT * FROM departments WHERE status = "Active" ORDER BY department_name')
        
        return render_template('employee_edit.html', employee=employee, departments=departments)
        
    except Exception as e:
        print(f"Load employee error: {e}")
        flash('Error loading employee data.', 'danger')
        return redirect(url_for('main.employees'))

@bp.route('/employees/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def delete_employee(id):
    try:
        # Get employee details before deletion for logging
        employees = db.execute_query('SELECT * FROM users WHERE id = ?', (id,))
        
        if not employees:
            flash('Employee not found!', 'danger')
            return redirect(url_for('main.employees'))
        
        employee = employees[0]
        
        # Don't allow deletion of admin user
        if employee['email'] == 'admin@tradeflow.com':
            flash('Cannot delete system administrator!', 'danger')
            return redirect(url_for('main.employees'))
        
        # Soft delete - update status to 'Inactive'
        db.execute_query('''
            UPDATE users 
            SET status = 'Inactive'
            WHERE id = ?
        ''', (id,))
        
        flash('Employee deactivated successfully!', 'success')
        
        # Log the deletion action
        log_activity(session['user_id'], f'Deactivated employee: {employee["name"]}', 'Employees')
        
    except Exception as e:
        print(f"Delete employee error: {e}")
        flash('Error deleting employee.', 'danger')
    
    return redirect(url_for('main.employees'))

@bp.route('/employees/reset-password/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def reset_employee_password(id):
    try:
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        
        if not new_password or not confirm_password:
            flash('Please fill in all password fields!', 'danger')
            return redirect(url_for('main.edit_employee', id=id))
        
        if new_password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('main.edit_employee', id=id))
        
        if len(new_password) < 8:
            flash('Password must be at least 8 characters long!', 'danger')
            return redirect(url_for('main.edit_employee', id=id))
        
        # Hash the new password
        password_hash = db.hash_password(new_password)
        
        # Update password
        db.execute_query('''
            UPDATE users 
            SET password_hash = ?, password_changed_date = ?
            WHERE id = ?
        ''', (password_hash, datetime.now(timezone.utc), id))
        
        flash('Password reset successfully!', 'success')
        
        # Log the password reset
        log_activity(session['user_id'], 'Reset employee password', 'Employees')
        
    except Exception as e:
        print(f"Reset password error: {e}")
        flash('Error resetting password.', 'danger')
    
    return redirect(url_for('main.edit_employee', id=id))

# ==================== DEPARTMENT ROUTES ====================
@bp.route('/departments')
@login_required
def departments():
    try:
        departments_list = db.execute_query('''
            SELECT * FROM departments 
            WHERE status = 'Active'
            ORDER BY department_name
        ''')
        return render_template('departments.html', departments=departments_list)
    except Exception as e:
        print(f"Departments error: {e}")
        flash('Error loading departments.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/departments/add', methods=['GET', 'POST'])
@login_required
def add_department():
    if request.method == 'POST':
        try:
            department_code = request.form.get('department_code', '').strip().upper()
            department_name = request.form.get('department_name', '').strip()
            description = request.form.get('description', '').strip()
            
            # Check if code already exists
            existing = db.execute_query('SELECT id FROM departments WHERE department_code = ?', (department_code,))
            if existing:
                flash('Department code already exists!', 'danger')
                return render_template('department_form.html')
            
            db.execute_query('''
                INSERT INTO departments (department_code, department_name, description, created_by)
                VALUES (?, ?, ?, ?)
            ''', (department_code, department_name, description, session['user_id']))
            
            flash('Department added successfully!', 'success')
            return redirect(url_for('main.departments'))
            
        except Exception as e:
            print(f"Add department error: {e}")
            flash('Error adding department. Please try again.', 'danger')
    
    return render_template('department_form.html')

@bp.route('/departments/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_department(id):
    if request.method == 'POST':
        try:
            department_code = request.form.get('department_code', '').strip().upper()
            department_name = request.form.get('department_name', '').strip()
            description = request.form.get('description', '').strip()
            status = request.form.get('status', 'Active').strip()
            
            # Check if code already exists (excluding current department)
            existing = db.execute_query('SELECT id FROM departments WHERE department_code = ? AND id != ?', 
                                       (department_code, id))
            if existing:
                flash('Department code already exists!', 'danger')
                departments = db.execute_query('SELECT * FROM departments WHERE id = ?', (id,))
                if departments:
                    return render_template('department_edit.html', department=departments[0])
                return redirect(url_for('main.departments'))
            
            db.execute_query('''
                UPDATE departments 
                SET department_code = ?, department_name = ?, description = ?, status = ?
                WHERE id = ?
            ''', (department_code, department_name, description, status, id))
            
            flash('Department updated successfully!', 'success')
            return redirect(url_for('main.departments'))
            
        except Exception as e:
            print(f"Edit department error: {e}")
            flash('Error updating department.', 'danger')
    
    # GET request
    try:
        departments_list = db.execute_query('SELECT * FROM departments WHERE id = ?', (id,))
        if not departments_list:
            flash('Department not found!', 'danger')
            return redirect(url_for('main.departments'))
        
        department = departments_list[0]
        return render_template('department_edit.html', department=department)
        
    except Exception as e:
        print(f"Load department error: {e}")
        flash('Error loading department data.', 'danger')
        return redirect(url_for('main.departments'))

@bp.route('/departments/delete/<int:id>', methods=['POST'])
@login_required
def delete_department(id):
    try:
        # Check if department has employees
        employees = db.execute_query("SELECT id FROM users WHERE department_id = ? AND status = 'Active'", (id,))
        if employees:
            flash('Cannot delete department. There are active employees in this department.', 'danger')
            return redirect(url_for('main.departments'))
        
        # Soft delete
        db.execute_query('''
            UPDATE departments 
            SET status = 'Inactive'
            WHERE id = ?
        ''', (id,))
        
        flash('Department deactivated successfully!', 'success')
        
    except Exception as e:
        print(f"Delete department error: {e}")
        flash('Error deleting department.', 'danger')
    
    return redirect(url_for('main.departments'))


# ==================== COMPANY ROUTES ====================
@bp.route('/companies')
@login_required
@role_required(['Owner', 'Admin']) 
def companies():
    try:
        companies = db.execute_query('''
            SELECT * FROM companies 
            WHERE status = 'Active'
            ORDER BY company_name
        ''')
        return render_template('company/companies.html', companies=companies)
    except Exception as e:
        print(f"Companies error: {e}")
        flash('Error loading companies.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/companies/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def add_company():
    if request.method == 'POST':
        try:
            # Get form data - ADD ALL MISSING FIELDS
            company_name = request.form.get('company_name', '').strip()
            gst_number = request.form.get('gst_number', '').strip()
            pan_number = request.form.get('pan_number', '').strip()
            iec_code = request.form.get('iec_code', '')  # ADDED
            address_line1 = request.form.get('address_line1', '').strip()
            address_line2 = request.form.get('address_line2', '').strip()
            city = request.form.get('city', '').strip()
            state = request.form.get('state', '').strip()
            phone = request.form.get('phone', '').strip()
            email = request.form.get('email', '').strip()
            bank_name = request.form.get('bank_name', '').strip()
            account_number = request.form.get('account_number', '').strip()
            ifsc_code = request.form.get('ifsc_code', '').strip()
            swift_code = request.form.get('swift_code', '')  # ADDED
            intermediary_bank = request.form.get('intermediary_bank', '')  # ADDED
            intermediary_swift = request.form.get('intermediary_swift', '')  # ADDED
            
            # Insert company with ALL FIELDS
            db.execute_query('''
                INSERT INTO companies (company_name, gst_number, pan_number, iec_code,
                                      address_line1, address_line2, city, state,
                                      phone, email, bank_name, account_number, 
                                      ifsc_code, swift_code, intermediary_bank, intermediary_swift,
                                      status, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?)
            ''', (company_name, gst_number, pan_number, iec_code, address_line1, 
                  address_line2, city, state, phone, email, bank_name, 
                  account_number, ifsc_code, swift_code, intermediary_bank, intermediary_swift,
                  session['user_id']))
            
            flash('Company added successfully!', 'success')
            return redirect(url_for('main.companies'))
            
        except Exception as e:
            print(f"Add company error: {e}")
            import traceback
            traceback.print_exc()
            flash('Error adding company. Please try again.', 'danger')
    
    return render_template('company_form.html')

@bp.route('/companies/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin']) 
def view_company(id):
    """View company details with all fields"""
    try:
        companies = db.execute_query('''
            SELECT * FROM companies WHERE id = ?
        ''', (id,))
        
        if not companies:
            flash('Company not found!', 'danger')
            return redirect(url_for('main.companies'))
        
        company = companies[0]
        
        # Ensure all fields exist (handle None values for display)
        company_details = {
            'id': company.get('id'),
            'company_name': company.get('company_name') or '-',
            'status': company.get('status') or 'Active',
            'gst_number': company.get('gst_number') or '-',
            'pan_number': company.get('pan_number') or '-',
            'iec_code': company.get('iec_code') or '-',
            'phone': company.get('phone') or '-',
            'email': company.get('email') or '-',
            'address_line1': company.get('address_line1') or '-',
            'address_line2': company.get('address_line2') or '-',
            'city': company.get('city') or '-',
            'state': company.get('state') or '-',
            'bank_name': company.get('bank_name') or '-',
            'account_number': company.get('account_number') or '-',
            'ifsc_code': company.get('ifsc_code') or '-',
            'swift_code': company.get('swift_code') or '-',
            'intermediary_bank': company.get('intermediary_bank') or '-',
            'intermediary_swift': company.get('intermediary_swift') or '-',
            'created_by': company.get('created_by'),
            'created_at': company.get('created_at')
        }
        
        # Log the view action
        log_activity(session['user_id'], f'Viewed company: {company_details["company_name"]}', 'Companies')
        
        return render_template('company_view.html', company=company_details)
        
    except Exception as e:
        print(f"View company error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading company details.', 'danger')
        return redirect(url_for('main.companies'))
    
@bp.route('/companies/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def edit_company(id):
    if request.method == 'POST':
        try:
            # Get form data - ADD ALL MISSING FIELDS
            company_name = request.form.get('company_name', '').strip()
            gst_number = request.form.get('gst_number', '').strip()
            pan_number = request.form.get('pan_number', '').strip()
            iec_code = request.form.get('iec_code', '')  # ADDED
            address_line1 = request.form.get('address_line1', '').strip()
            address_line2 = request.form.get('address_line2', '').strip()
            city = request.form.get('city', '').strip()
            state = request.form.get('state', '').strip()
            phone = request.form.get('phone', '').strip()
            email = request.form.get('email', '').strip()
            bank_name = request.form.get('bank_name', '').strip()
            account_number = request.form.get('account_number', '').strip()
            ifsc_code = request.form.get('ifsc_code', '').strip()
            swift_code = request.form.get('swift_code', '')  # ADDED
            intermediary_bank = request.form.get('intermediary_bank', '')  # ADDED
            intermediary_swift = request.form.get('intermediary_swift', '')  # ADDED
            status = request.form.get('status', 'Active').strip()
            
            # Update company with ALL FIELDS
            db.execute_query('''
                UPDATE companies 
                SET company_name = ?, gst_number = ?, pan_number = ?, iec_code = ?,
                    address_line1 = ?, address_line2 = ?, city = ?, state = ?,
                    phone = ?, email = ?, bank_name = ?, account_number = ?,
                    ifsc_code = ?, swift_code = ?, intermediary_bank = ?, intermediary_swift = ?,
                    status = ?
                WHERE id = ?
            ''', (company_name, gst_number, pan_number, iec_code, address_line1, 
                  address_line2, city, state, phone, email, bank_name, 
                  account_number, ifsc_code, swift_code, intermediary_bank, intermediary_swift, 
                  status, id))
            
            flash('Company updated successfully!', 'success')
            
            # Log the update action
            log_activity(session['user_id'], f'Updated company: {company_name}', 'Companies')
            
            return redirect(url_for('main.companies'))
            
        except Exception as e:
            print(f"Edit company error: {e}")
            import traceback
            traceback.print_exc()
            flash('Error updating company. Please try again.', 'danger')
    
    # GET request - load company data
    try:
        companies = db.execute_query('SELECT * FROM companies WHERE id = ?', (id,))
        
        if not companies:
            flash('Company not found!', 'danger')
            return redirect(url_for('main.companies'))
        
        company = companies[0]
        return render_template('company_edit.html', company=company)
        
    except Exception as e:
        print(f"Load company error: {e}")
        flash('Error loading company data.', 'danger')
        return redirect(url_for('main.companies'))
    
@bp.route('/companies/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin']) 
def delete_company(id):
    """Deactivate a company (soft delete)"""
    try:
        # Get company details before deletion for logging
        companies = db.execute_query('''
            SELECT * FROM companies WHERE id = ?
        ''', (id,))
        
        if not companies:
            flash('Company not found!', 'danger')
            return redirect(url_for('main.companies'))
        
        company = companies[0]
        company_name = company.get('company_name', 'Unknown Company')
        
        # Check if company has any active transactions or references
        # (Optional: Add checks here if you want to prevent deletion of companies with active records)
        
        # Check for active sales invoices
        sales_invoices = db.execute_query('''
            SELECT COUNT(*) as count FROM sales_invoices 
            WHERE status != 'Cancelled' AND company_id = ?
        ''', (id,))
        
        # Check for active purchase orders
        purchase_orders = db.execute_query('''
            SELECT COUNT(*) as count FROM purchase_orders 
            WHERE status != 'Cancelled' AND company_id = ?
        ''', (id,))
        
        has_active_transactions = False
        warning_message = ""
        
        if sales_invoices and sales_invoices[0]['count'] > 0:
            has_active_transactions = True
            warning_message += f"{sales_invoices[0]['count']} active sales invoice(s). "
        
        if purchase_orders and purchase_orders[0]['count'] > 0:
            has_active_transactions = True
            warning_message += f"{purchase_orders[0]['count']} active purchase order(s). "
        
        # If there are active transactions, ask for confirmation
        if has_active_transactions:
            # Check if this is a confirmation request
            confirm = request.form.get('confirm', 'false').lower() == 'true'
            
            if not confirm:
                # Return a warning response for AJAX or redirect for form submission
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return {
                        'success': False, 
                        'warning': True,
                        'message': f'Company has {warning_message} Are you sure you want to deactivate?',
                        'company_name': company_name
                    }, 200
                else:
                    # Show warning page for non-AJAX requests
                    return render_template('company_delete_warning.html',
                                         company=company,
                                         warning_message=warning_message)
        
        # Soft delete - update status to 'Inactive'
        db.execute_query('''
            UPDATE companies 
            SET status = 'Inactive',
                updated_at = GETDATE()
            WHERE id = ?
        ''', (id,))
        
        # Log the deletion action
        log_activity(session['user_id'], 
                    f'Deactivated company: {company_name}', 
                    'Companies',
                    {'company_id': id, 'company_name': company_name})
        
        flash(f'Company "{company_name}" deactivated successfully!', 'success')
        
        # Return response based on request type
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return {'success': True, 'message': 'Company deactivated successfully!'}
        else:
            return redirect(url_for('main.companies'))
        
    except Exception as e:
        print(f"Delete company error: {e}")
        import traceback
        traceback.print_exc()
        
        error_msg = f'Error deleting company: {str(e)[:100]}'
        flash(error_msg, 'danger')
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return {'success': False, 'error': error_msg}, 400
        else:
            return redirect(url_for('main.companies'))
        # ==================== CUSTOMER ROUTES ====================
@bp.route('/customers')
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def customers():
    try:
        customers = db.execute_query('''
            SELECT c.*, ct.type_name as customer_type_name, pt.term_name as payment_term_name
            FROM customers c
            LEFT JOIN customer_types ct ON c.customer_type_id = ct.id
            LEFT JOIN payment_terms pt ON c.payment_term_id = pt.id
            WHERE c.status = 'Active'
            ORDER BY c.customer_name
        ''')
        return render_template('customer/customers.html', customers=customers)
    except Exception as e:
        print(f"Customers error: {e}")
        flash('Error loading customers.', 'danger')
        return redirect(url_for('main.dashboard'))
@bp.route('/customers/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def add_customer():
    if request.method == 'POST':
        try:
            # DEBUG: Print all form data
            print("=== FORM DATA ===")
            for key, value in request.form.items():
                print(f"{key}: '{value}'")
            
            # Get form data
            customer_code = request.form.get('customer_code', '').strip()
            customer_name = request.form.get('customer_name', '').strip()
            customer_type_id = request.form.get('customer_type_id', '').strip()
            customer_type_text = request.form.get('customer_type', '').strip()
            
            # If customer_type_text is empty, look it up
            if customer_type_id and not customer_type_text:
                type_result = db.execute_query(
                    "SELECT type_name FROM customer_types WHERE id = ?", 
                    (customer_type_id,)
                )
                if type_result and len(type_result) > 0:
                    customer_type_text = type_result[0]['type_name']
                else:
                    customer_type_text = 'General'
            
            # Get other form data
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            contact_person = request.form.get('contact_person', '').strip()
            gst_number = request.form.get('gst_number', '').strip()
            address_line1 = request.form.get('address_line1', '').strip()
            address_line2 = request.form.get('address_line2', '').strip()
            city = request.form.get('city', '').strip()
            state = request.form.get('state', '').strip()
            country = request.form.get('country', '').strip()
            postal_code = request.form.get('postal_code', '').strip()
            payment_term_id = request.form.get('payment_terms', '').strip()
            credit_limit = request.form.get('credit_limit', '0').strip()
            
            # Get payment terms text
            payment_terms_text = ''
            if payment_term_id:
                term_result = db.execute_query(
                    "SELECT term_name FROM payment_terms WHERE id = ?", 
                    (payment_term_id,)
                )
                if term_result and len(term_result) > 0:
                    payment_terms_text = term_result[0]['term_name']
            
            # Validate required fields
            if not all([customer_code, customer_name, customer_type_id]):
                flash('Customer Code, Name, and Type are required!', 'danger')
                return reload_form_with_dropdowns()
            
            # Validate numeric fields
            try:
                credit_limit_value = float(credit_limit) if credit_limit else 0.0
            except ValueError:
                flash('Credit Limit must be a valid number', 'danger')
                return reload_form_with_dropdowns()
            
            # Check if customer code already exists
            existing = db.execute_query(
                "SELECT id FROM customers WHERE customer_code = ?", 
                (customer_code,)
            )
            if existing:
                flash('Customer Code already exists!', 'danger')
                return reload_form_with_dropdowns()
            
            print("=== EXECUTING INSERT QUERY ===")
            print(f"customer_type_text: {customer_type_text}")
            print(f"payment_terms_text: {payment_terms_text}")
            print(f"credit_limit_value: {credit_limit_value}")
            
            # Insert into database
            db.execute_query('''
                INSERT INTO customers (
                    customer_code, customer_name, customer_type, customer_type_id,
                    email, phone, contact_person, gst_number,
                    address_line1, address_line2, city, state, country, postal_code,
                    payment_terms, credit_limit, status, created_by, created_at, payment_term_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, GETDATE(), ?)
            ''', (
                customer_code, customer_name, customer_type_text, int(customer_type_id),
                email or None, phone or None, contact_person or None, gst_number or None,
                address_line1 or None, address_line2 or None, city or None, state or None, 
                country or None, postal_code or None,
                payment_terms_text or None, credit_limit_value,
                session['user_id'], int(payment_term_id) if payment_term_id else None
            ))
            
            print("=== INSERT SUCCESSFUL ===")
            flash('Customer added successfully!', 'success')
            return redirect(url_for('main.customers'))
            
        except Exception as e:
            print(f"=== ERROR adding customer: {e} ===")
            flash(f'Error adding customer: {str(e)[:100]}', 'danger')
            return reload_form_with_dropdowns()
          
    # GET request - load form with dropdowns
    return load_form_with_dropdowns()
def load_form_with_dropdowns():
    """Load form with customer_types and payment_terms dropdowns"""
    try:
        customer_types = db.execute_query("""
            SELECT id, type_name 
            FROM customer_types 
            WHERE status = 'Active' 
            ORDER BY type_name
        """)
        payment_terms = db.execute_query("""
            SELECT id, term_name 
            FROM payment_terms 
            WHERE status = 'Active' 
            ORDER BY days
        """)
        return render_template('customer_form.html', 
                              customer_types=customer_types or [],
                              payment_terms=payment_terms or [])
    except Exception as e:
        print(f"Error loading dropdowns: {e}")
        flash('Error loading form data.', 'danger')
        return redirect(url_for('main.customers'))


def reload_form_with_dropdowns():
    """Reload form with dropdowns when validation fails"""
    customer_types = db.execute_query("""
        SELECT id, type_name 
        FROM customer_types 
        WHERE status = 'Active' 
        ORDER BY type_name
    """) or []
    payment_terms = db.execute_query("""
        SELECT id, term_name 
        FROM payment_terms 
        WHERE status = 'Active' 
        ORDER BY days
    """) or []
    return render_template('customer_form.html', 
                          customer_types=customer_types,
                          payment_terms=payment_terms)
@bp.route('/customers/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def view_customer(id):
    try:
        customers = db.execute_query('''
            SELECT c.*, ct.type_name as customer_type_name, pt.term_name as payment_term_name
            FROM customers c
            LEFT JOIN customer_types ct ON c.customer_type_id = ct.id
            LEFT JOIN payment_terms pt ON c.payment_term_id = pt.id
            WHERE c.id = ?
        ''', (id,))
        
        if not customers:
            flash('Customer not found!', 'danger')
            return redirect(url_for('main.customers'))
        
        customer = customers[0]
        
        # Log the view action
        log_activity(session['user_id'], f'Viewed customer: {customer["customer_name"]}', 'Customers')
        
        return render_template('customer_view.html', customer=customer)
        
    except Exception as e:
        print(f"View customer error: {e}")
        flash('Error loading customer details.', 'danger')
        return redirect(url_for('main.customers'))

@bp.route('/customers/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def edit_customer(id):
    if request.method == 'POST':
        try:
            # Helper function to convert empty strings to None
            def nvl(value):
                return None if value == '' else value

            # Get form data and clean it
            customer_code = request.form.get('customer_code', '').strip()
            customer_name = request.form.get('customer_name', '').strip()
            customer_type_id = nvl(request.form.get('customer_type_id', '').strip())
            email = nvl(request.form.get('email', '').strip())
            phone = nvl(request.form.get('phone', '').strip())
            contact_person = nvl(request.form.get('contact_person', '').strip())
            gst_number = nvl(request.form.get('gst_number', '').strip())
            address_line1 = nvl(request.form.get('address_line1', '').strip())
            address_line2 = nvl(request.form.get('address_line2', '').strip())
            city = nvl(request.form.get('city', '').strip())
            state = nvl(request.form.get('state', '').strip())
            payment_term_id = nvl(request.form.get('payment_term_id', '').strip())
            # Convert credit_limit to float or None
            credit_limit_raw = request.form.get('credit_limit', '').strip()
            credit_limit = float(credit_limit_raw) if credit_limit_raw else None
            status = request.form.get('status', 'Active').strip()

            # Update customer
            db.execute_query('''
                UPDATE customers 
                SET customer_code = ?, customer_name = ?, customer_type_id = ?,
                    email = ?, phone = ?, contact_person = ?, gst_number = ?,
                    address_line1 = ?, address_line2 = ?, city = ?, state = ?,
                    payment_term_id = ?, credit_limit = ?, status = ?
                WHERE id = ?
            ''', (customer_code, customer_name, customer_type_id, email, phone,
                  contact_person, gst_number, address_line1, address_line2,
                  city, state, payment_term_id, credit_limit, status, id))

            flash('Customer updated successfully!', 'success')
            log_activity(session['user_id'], f'Updated customer: {customer_name}', 'Customers')
            return redirect(url_for('main.customers'))

        except Exception as e:
            print(f"Edit customer error: {e}")
            # Optionally flash a more specific message for debugging (remove in production)
            flash(f'Error updating customer: {str(e)}', 'danger')
            # Re-render the form with the submitted data (you may want to pass back the form data)
            return redirect(url_for('main.edit_customer', id=id))

    # GET request - load customer data and dynamic dropdowns
    try:
        customers = db.execute_query('SELECT * FROM customers WHERE id = ?', (id,))
        if not customers:
            flash('Customer not found!', 'danger')
            return redirect(url_for('main.customers'))

        customer = customers[0]
        customer_types = db.execute_query("SELECT * FROM customer_types WHERE status = 'Active' ORDER BY type_name")
        payment_terms = db.execute_query("SELECT * FROM payment_terms WHERE status = 'Active' ORDER BY days")

        return render_template('customer_edit.html', 
                              customer=customer, 
                              customer_types=customer_types, 
                              payment_terms=payment_terms)

    except Exception as e:
        print(f"Load customer error: {e}")
        flash('Error loading customer data.', 'danger')
        return redirect(url_for('main.customers'))
@bp.route('/customers/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def delete_customer(id):
    try:
        # Get customer details before deletion for logging
        customers = db.execute_query('SELECT * FROM customers WHERE id = ?', (id,))
        
        if not customers:
            flash('Customer not found!', 'danger')
            return redirect(url_for('main.customers'))
        
        customer = customers[0]
        
        # Soft delete - update status to 'Inactive'
        db.execute_query('''
            UPDATE customers 
            SET status = 'Inactive'
            WHERE id = ?
        ''', (id,))
        
        flash('Customer deactivated successfully!', 'success')
        
        # Log the deletion action
        log_activity(session['user_id'], f'Deactivated customer: {customer["customer_name"]}', 'Customers')
        
    except Exception as e:
        print(f"Delete customer error: {e}")
        flash('Error deleting customer.', 'danger')
    
    return redirect(url_for('main.customers'))

# ==================== SUPPLIER ROUTES ====================
@bp.route('/suppliers')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def suppliers():
    try:
        suppliers = db.execute_query('''
            SELECT s.*, st.type_name as supplier_type_name
            FROM suppliers s
            LEFT JOIN supplier_types st ON s.supplier_type_id = st.id
            WHERE s.status = 'Active'
            ORDER BY s.supplier_name
        ''')
        return render_template('supplier/suppliers.html', suppliers=suppliers)
    except Exception as e:
        print(f"Suppliers error: {e}")
        flash('Error loading suppliers.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/suppliers/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def add_supplier():
    if request.method == 'POST':
        try:
            # Get form data
            supplier_code = request.form.get('supplier_code', '').strip()
            supplier_name = request.form.get('supplier_name', '').strip()
            supplier_type_id = request.form.get('supplier_type', '').strip()  # This is the ID from dropdown
            
            # FIX: Get supplier type name from database using execute_query
            supplier_type = 'General'  # Default value
            if supplier_type_id:
                # Use execute_query instead of fetch_one
                type_result = db.execute_query(
                    "SELECT type_name FROM supplier_types WHERE id = ?", 
                    (supplier_type_id,)
                )
                if type_result and len(type_result) > 0:
                    supplier_type = type_result[0]['type_name']  # Access by column name
            
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            address_line1 = request.form.get('address_line1', '').strip()
            address_line2 = request.form.get('address_line2', '').strip()
            city = request.form.get('city', '').strip()
            state = request.form.get('state', '').strip()
            country = request.form.get('country', '').strip()
            postal_code = request.form.get('postal_code', '').strip()
            gst_number = request.form.get('gst_number', '').strip()
            pan_number = request.form.get('pan_number', '').strip()
            bank_name = request.form.get('bank_name', '').strip()
            account_number = request.form.get('account_number', '').strip()
            ifsc_code = request.form.get('ifsc_code', '').strip()
            
            # Validate GST number length (max 15 chars)
            if len(gst_number) > 15:
                flash('GST number must be 15 characters or less', 'danger')
                supplier_types = db.execute_query("SELECT id, type_name FROM supplier_types WHERE status='Active'")
                return render_template('supplier_form.html', supplier_types=supplier_types)
            
            # Validate PAN number length (max 10 chars)
            if len(pan_number) > 10:
                flash('PAN number must be 10 characters or less', 'danger')
                supplier_types = db.execute_query("SELECT id, type_name FROM supplier_types WHERE status='Active'")
                return render_template('supplier_form.html', supplier_types=supplier_types)
            
            # Insert supplier with BOTH supplier_type (text) and supplier_type_id (id)
            db.execute_query('''
                INSERT INTO suppliers (
                    supplier_code, supplier_name, supplier_type, supplier_type_id,
                    email, phone, address_line1, address_line2,
                    city, state, country, postal_code,
                    gst_number, pan_number, bank_name, account_number,
                    ifsc_code, status, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, GETDATE())
            ''', (
                supplier_code, supplier_name, supplier_type, 
                int(supplier_type_id) if supplier_type_id else None,
                email or None, phone or None, address_line1 or None, address_line2 or None,
                city or None, state or None, country or None, postal_code or None,
                gst_number or None, pan_number or None, bank_name or None, account_number or None,
                ifsc_code or None, session['user_id']
            ))
            
            flash('Supplier added successfully!', 'success')
            return redirect(url_for('main.suppliers'))
            
        except Exception as e:
            print(f"Add supplier error: {e}")
            supplier_types = db.execute_query("SELECT id, type_name FROM supplier_types WHERE status='Active'")
            flash(f'Error adding supplier: {str(e)[:100]}', 'danger')
            return render_template('supplier_form.html', supplier_types=supplier_types)
    
    # GET request - load supplier_types
    try:
        supplier_types = db.execute_query("SELECT id, type_name FROM supplier_types WHERE status='Active' ORDER BY type_name")
        return render_template('supplier_form.html', supplier_types=supplier_types)
    except Exception as e:
        print(f"Load dropdowns error: {e}")
        flash('Error loading form data.', 'danger')
        return redirect(url_for('main.suppliers'))
       
@bp.route('/suppliers/view/<int:id>') 
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def view_supplier(id):
    try:
        suppliers = db.execute_query('''
            SELECT s.*, st.type_name as supplier_type_name
            FROM suppliers s
            LEFT JOIN supplier_types st ON s.supplier_type_id = st.id
            WHERE s.id = ?
        ''', (id,))
        
        if not suppliers:
            flash('Supplier not found!', 'danger')
            return redirect(url_for('main.suppliers'))
        
        supplier = suppliers[0]
        
        # Log the view action
        log_activity(session['user_id'], f'Viewed supplier: {supplier["supplier_name"]}', 'Suppliers')
        
        return render_template('supplier_view.html', supplier=supplier)
        
    except Exception as e:
        print(f"View supplier error: {e}")
        flash('Error loading supplier details.', 'danger')
        return redirect(url_for('main.suppliers'))

@bp.route('/suppliers/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def edit_supplier(id):
    if request.method == 'POST':
        try:
            # Get form data
            supplier_code = request.form.get('supplier_code', '').strip()
            supplier_name = request.form.get('supplier_name', '').strip()
            supplier_type_id = request.form.get('supplier_type', '').strip()
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            gst_number = request.form.get('gst_number', '').strip()
            pan_number = request.form.get('pan_number', '').strip()
            address_line1 = request.form.get('address_line1', '').strip()
            address_line2 = request.form.get('address_line2', '').strip()
            city = request.form.get('city', '').strip()
            state = request.form.get('state', '').strip()
            bank_name = request.form.get('bank_name', '').strip()
            account_number = request.form.get('account_number', '').strip()
            ifsc_code = request.form.get('ifsc_code', '').strip()
            status = request.form.get('status', 'Active').strip()
            
            # Update supplier
            db.execute_query('''
                UPDATE suppliers 
                SET supplier_code = ?, supplier_name = ?, supplier_type_id = ?,
                    email = ?, phone = ?, gst_number = ?, pan_number = ?,
                    address_line1 = ?, address_line2 = ?, city = ?, state = ?,
                    bank_name = ?, account_number = ?, ifsc_code = ?, status = ?
                WHERE id = ?
            ''', (supplier_code, supplier_name, supplier_type_id, email, phone,
                  gst_number, pan_number, address_line1, address_line2,
                  city, state, bank_name, account_number, ifsc_code, status, id))
            
            flash('Supplier updated successfully!', 'success')
            
            # Log the update action
            log_activity(session['user_id'], f'Updated supplier: {supplier_name}', 'Suppliers')
            
            return redirect(url_for('main.suppliers'))
            
        except Exception as e:
            print(f"Edit supplier error: {e}")
            flash('Error updating supplier. Please try again.', 'danger')
    
    # GET request - load supplier data and dynamic dropdowns
    try:
        suppliers = db.execute_query('SELECT * FROM suppliers WHERE id = ?', (id,))
        
        if not suppliers:
            flash('Supplier not found!', 'danger')
            return redirect(url_for('main.suppliers'))
        
        supplier = suppliers[0]
        supplier_types = db.execute_query("SELECT * FROM supplier_types WHERE status = 'Active' ORDER BY type_name")
        
        return render_template('supplier_edit.html', 
                              supplier=supplier, 
                              supplier_types=supplier_types)
        
    except Exception as e:
        print(f"Load supplier error: {e}")
        flash('Error loading supplier data.', 'danger')
        return redirect(url_for('main.suppliers'))

@bp.route('/suppliers/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def delete_supplier(id):
    try:
        # Get supplier details before deletion for logging
        suppliers = db.execute_query('SELECT * FROM suppliers WHERE id = ?', (id,))
        
        if not suppliers:
            flash('Supplier not found!', 'danger')
            return redirect(url_for('main.suppliers'))
        
        supplier = suppliers[0]
        
        # Soft delete - update status to 'Inactive'
        db.execute_query('''
            UPDATE suppliers 
            SET status = 'Inactive'
            WHERE id = ?
        ''', (id,))
        
        flash('Supplier deactivated successfully!', 'success')
        
        # Log the deletion action
        log_activity(session['user_id'], f'Deactivated supplier: {supplier["supplier_name"]}', 'Suppliers')
        
    except Exception as e:
        print(f"Delete supplier error: {e}")
        flash('Error deleting supplier.', 'danger')
    
    return redirect(url_for('main.suppliers'))

# ==================== CUSTOMER TYPE ROUTES ====================
@bp.route('/customer-types')
@login_required
def customer_types():
    try:
        types = db.execute_query('''
            SELECT * FROM customer_types 
            WHERE status = 'Active'
            ORDER BY type_name
        ''')
        return render_template('customer_types.html', types=types)
    except Exception as e:
        print(f"Customer types error: {e}")
        flash('Error loading customer types.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/customer-types/add', methods=['GET', 'POST'])
@login_required
def add_customer_type():
    if request.method == 'POST':
        try:
            type_code = request.form.get('type_code', '').strip().upper()
            type_name = request.form.get('type_name', '').strip()
            description = request.form.get('description', '').strip()
            
            # Check if code already exists
            existing = db.execute_query('SELECT id FROM customer_types WHERE type_code = ?', (type_code,))
            if existing:
                flash('Customer type code already exists!', 'danger')
                return render_template('customer_type_form.html')
            
            db.execute_query('''
                INSERT INTO customer_types (type_code, type_name, description, created_by)
                VALUES (?, ?, ?, ?)
            ''', (type_code, type_name, description, session['user_id']))
            
            flash('Customer type added successfully!', 'success')
            return redirect(url_for('main.customer_types'))
            
        except Exception as e:
            print(f"Add customer type error: {e}")
            flash('Error adding customer type. Please try again.', 'danger')
    
    return render_template('customer_type_form.html')

# ==================== SUPPLIER TYPE ROUTES ====================
@bp.route('/supplier-types')
@login_required
def supplier_types():
    try:
        types = db.execute_query('''
            SELECT * FROM supplier_types 
            WHERE status = 'Active'
            ORDER BY type_name
        ''')
        return render_template('supplier_types.html', types=types)
    except Exception as e:
        print(f"Supplier types error: {e}")
        flash('Error loading supplier types.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/supplier-types/add', methods=['GET', 'POST'])
@login_required
def add_supplier_type():
    if request.method == 'POST':
        try:
            type_code = request.form.get('type_code', '').strip().upper()
            type_name = request.form.get('type_name', '').strip()
            description = request.form.get('description', '').strip()
            
            # Check if code already exists
            existing = db.execute_query('SELECT id FROM supplier_types WHERE type_code = ?', (type_code,))
            if existing:
                flash('Supplier type code already exists!', 'danger')
                return render_template('supplier_type_form.html')
            
            db.execute_query('''
                INSERT INTO supplier_types (type_code, type_name, description, created_by)
                VALUES (?, ?, ?, ?)
            ''', (type_code, type_name, description, session['user_id']))
            
            flash('Supplier type added successfully!', 'success')
            return redirect(url_for('main.supplier_types'))
            
        except Exception as e:
            print(f"Add supplier type error: {e}")
            flash('Error adding supplier type. Please try again.', 'danger')
    
    return render_template('supplier_type_form.html')

# ==================== PAYMENT TERMS ROUTES ====================
@bp.route('/payment-terms')
@login_required
def payment_terms():
    try:
        terms = db.execute_query('''
            SELECT * FROM payment_terms 
            WHERE status = 'Active'
            ORDER BY days
        ''')
        return render_template('payment_terms.html', terms=terms)
    except Exception as e:
        print(f"Payment terms error: {e}")
        flash('Error loading payment terms.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/payment-terms/add', methods=['GET', 'POST'])
@login_required
def add_payment_term():
    if request.method == 'POST':
        try:
            term_code = request.form.get('term_code', '').strip().upper()
            term_name = request.form.get('term_name', '').strip()
            days = request.form.get('days', '0').strip()
            description = request.form.get('description', '').strip()
            
            # Check if code already exists
            existing = db.execute_query('SELECT id FROM payment_terms WHERE term_code = ?', (term_code,))
            if existing:
                flash('Payment term code already exists!', 'danger')
                return render_template('payment_term_form.html')
            
            db.execute_query('''
                INSERT INTO payment_terms (term_code, term_name, days, description, created_by)
                VALUES (?, ?, ?, ?, ?)
            ''', (term_code, term_name, days, description, session['user_id']))
            
            flash('Payment term added successfully!', 'success')
            return redirect(url_for('main.payment_terms'))
            
        except Exception as e:
            print(f"Add payment term error: {e}")
            flash('Error adding payment term. Please try again.', 'danger')
    
    return render_template('payment_term_form.html')

# ==================== API ROUTES ====================
@bp.route('/api/check-session', methods=['GET', 'POST'])
@login_required
def api_check_session():
    """API endpoint to check and reset session activity"""
    session['last_activity'] = datetime.now(timezone.utc).isoformat()
    return {'status': 'active'}

# Favicon route to avoid 404
@bp.route('/favicon.ico')
def favicon():
    return '', 204

@bp.route('/debug')
def debug():
    import os
    return f"Debug: Database connection working"


# ==================== TRANSACTION ROUTES ====================

@bp.route('/transactions')
@login_required
def transactions():
    """Main transactions dashboard"""
    try:
        # Get user roles for permissions
        roles = db.execute_query('''
            SELECT r.name 
            FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        ''', (session['user_id'],))
        user_roles = [r['name'] for r in roles] if roles else []
        
        return render_template('transactions/index.html', user_roles=user_roles)
    except Exception as e:
        print(f"Transactions error: {e}")
        flash('Error loading transactions dashboard.', 'danger')
        return redirect(url_for('main.dashboard'))

# ==================== PRODUCT ROUTES ====================
@bp.route('/products')
@login_required
def products():
    try:
        products = db.execute_query('''
            SELECT * FROM products 
            WHERE status = 'Active'
            ORDER BY product_name
        ''')
        return render_template('products/products.html', products=products or [])
    except Exception as e:
        print(f"Products error: {e}")
        flash('Error loading products.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/products/create', methods=['GET', 'POST'])
@login_required
def create_product():
    if request.method == 'POST':
        try:
            # Get form data and insert product
            product_code = request.form.get('product_code', '').strip()
            product_name = request.form.get('product_name', '').strip()
            category = request.form.get('category', '').strip()
            hsn_code = request.form.get('hsn_code', '').strip()
            unit = request.form.get('unit', '').strip()
            sale_price = request.form.get('sale_price', '0').strip()
            gst_rate = request.form.get('gst_rate', '0').strip()
            
            db.execute_query('''
                INSERT INTO products (product_code, product_name, category, hsn_code, 
                                     unit, sale_price, gst_rate, status, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?, GETDATE())
            ''', (product_code, product_name, category, hsn_code, unit, 
                  float(sale_price), float(gst_rate), session['user_id']))
            
            flash('Product added successfully!', 'success')
            return redirect(url_for('main.products'))
            
        except Exception as e:
            print(f"Create product error: {e}")
            flash('Error adding product.', 'danger')
    
    return render_template('products/product_form.html')

# ==================== REPORT ROUTES ====================
@bp.route('/reports')
@login_required
def reports_index():
    """Reports Dashboard"""
    try:
        # Get user roles
        roles = db.execute_query('''
            SELECT r.name 
            FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        ''', (session['user_id'],))
        user_roles = [r['name'] for r in roles] if roles else []
        
        # Get basic stats
        stats = {}
        
        try:
            total_customers = db.execute_query("SELECT COUNT(*) as count FROM customers WHERE status = 'Active'")
            stats['customers'] = total_customers[0]['count'] if total_customers else 0
        except:
            stats['customers'] = 0
            
        try:
            total_suppliers = db.execute_query("SELECT COUNT(*) as count FROM suppliers WHERE status = 'Active'")
            stats['suppliers'] = total_suppliers[0]['count'] if total_suppliers else 0
        except:
            stats['suppliers'] = 0
            
        try:
            total_invoices = db.execute_query("SELECT COUNT(*) as count FROM sales_invoices")
            stats['invoices'] = total_invoices[0]['count'] if total_invoices else 0
        except:
            stats['invoices'] = 0
            
        try:
            total_orders = db.execute_query("SELECT COUNT(*) as count FROM purchase_orders")
            stats['orders'] = total_orders[0]['count'] if total_orders else 0
        except:
            stats['orders'] = 0
        
        return render_template('reports/index.html', 
                             user_roles=user_roles,
                             stats=stats)
    except Exception as e:
        print(f"Reports index error: {e}")
        flash('Error loading reports dashboard.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/reports/sales')
@login_required
@role_required(['Owner', 'Admin', 'Sales']) 
def sales_reports():
    """Sales Reports - HTML view & export redirect"""
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    export_format = request.args.get('export')  # csv, pdf, excel

    # If export is requested, redirect to the export route
    if export_format:
        url = url_for('main.export_sales', format=export_format)
        return redirect(f"{url}?date_from={date_from}&date_to={date_to}")

    # Otherwise, render the HTML report
    query = '''
        SELECT si.*, c.customer_name
        FROM sales_invoices si
        LEFT JOIN customers c ON si.customer_id = c.id
        WHERE 1=1
    '''
    params = []
    if date_from:
        query += " AND si.invoice_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND si.invoice_date <= ?"
        params.append(date_to)
    query += " ORDER BY si.invoice_date DESC"

    sales_data = db.execute_query(query, tuple(params)) or []
    total_sales = sum(float(item.get('total_amount', 0) or 0) for item in sales_data)

    return render_template('reports/sales_reports.html',
                           sales_data=sales_data,
                           total_sales=total_sales,
                           date_from=date_from,
                           date_to=date_to)
  

@bp.route('/reports/sales/export/<format>')
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def export_sales(format):
    """Export sales report as CSV, Excel, or PDF"""
    import io
    import csv
    from datetime import datetime
    import traceback

    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    # ---------- Reuse the exact same query as sales_reports ----------
    query = '''
        SELECT si.*, c.customer_name
        FROM sales_invoices si
        LEFT JOIN customers c ON si.customer_id = c.id
        WHERE 1=1
    '''
    params = []
    if date_from:
        query += " AND si.invoice_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND si.invoice_date <= ?"
        params.append(date_to)
    query += " ORDER BY si.invoice_date DESC"

    sales_data = db.execute_query(query, tuple(params)) or []

    # ========== CSV EXPORT ==========
    if format == 'csv':
        output = io.StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow(['SALES REPORT – TRADEFLOW PRO'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Date Range', f"{date_from} to {date_to}" if date_from or date_to else 'All Dates'])
        writer.writerow([])
        writer.writerow(['Invoice #', 'Customer', 'Date', 'Total (₹)', 'Paid (₹)', 'Balance (₹)', 'Status'])

        # Data
        for inv in sales_data:
            total = float(inv.get('total_amount', 0) or 0)
            paid = float(inv.get('paid_amount', 0) or 0)
            balance = total - paid
            writer.writerow([
                inv.get('invoice_number', ''),
                inv.get('customer_name', ''),
                str(inv.get('invoice_date', ''))[:10],
                f"{total:,.2f}",
                f"{paid:,.2f}",
                f"{balance:,.2f}",
                inv.get('status', '')
            ])

        output.seek(0)
        filename = f"sales_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            download_name=filename,
            as_attachment=True,
            mimetype='text/csv'
        )

    # ========== EXCEL EXPORT ==========
    elif format == 'excel':
        try:
            import pandas as pd

            # Prepare data
            data = []
            for inv in sales_data:
                total = float(inv.get('total_amount', 0) or 0)
                paid = float(inv.get('paid_amount', 0) or 0)
                data.append({
                    'Invoice Number': inv.get('invoice_number', ''),
                    'Customer': inv.get('customer_name', ''),
                    'Date': str(inv.get('invoice_date', ''))[:10],
                    'Total (₹)': total,
                    'Paid (₹)': paid,
                    'Balance (₹)': total - paid,
                    'Status': inv.get('status', '')
                })

            df = pd.DataFrame(data)
            output = io.BytesIO()

            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                # Summary sheet
                summary = pd.DataFrame([{
                    'Report Generated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'Date From': date_from or 'All',
                    'Date To': date_to or 'All',
                    'Total Invoices': len(sales_data),
                    'Total Sales (₹)': sum(d['Total (₹)'] for d in data),
                    'Total Paid (₹)': sum(d['Paid (₹)'] for d in data),
                    'Total Outstanding (₹)': sum(d['Balance (₹)'] for d in data)
                }])
                summary.to_excel(writer, sheet_name='Summary', index=False)

                # Details sheet
                if not df.empty:
                    df.to_excel(writer, sheet_name='Invoices', index=False)

            output.seek(0)
            filename = f"sales_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            return send_file(
                output,
                download_name=filename,
                as_attachment=True,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )

        except ImportError:
            flash('Excel export requires pandas and openpyxl. Run: pip install pandas openpyxl', 'warning')
            return redirect(url_for('main.sales_reports', date_from=date_from, date_to=date_to))

    # ========== PDF EXPORT ==========
    elif format == 'pdf':
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import inch

            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4,
                                    rightMargin=36, leftMargin=36,
                                    topMargin=36, bottomMargin=18)
            story = []
            styles = getSampleStyleSheet()

            # Title
            story.append(Paragraph("Sales Report", styles['Title']))
            story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
            if date_from or date_to:
                story.append(Paragraph(f"Period: {date_from or 'Start'} to {date_to or 'End'}", styles['Normal']))
            story.append(Spacer(1, 0.2 * inch))

            # Summary statistics
            total_sales = sum(float(i.get('total_amount', 0) or 0) for i in sales_data)
            total_paid = sum(float(i.get('paid_amount', 0) or 0) for i in sales_data)
            total_balance = total_sales - total_paid

            summary_data = [
                ['Total Invoices', len(sales_data)],
                ['Total Sales (₹)', f"{total_sales:,.2f}"],
                ['Total Paid (₹)', f"{total_paid:,.2f}"],
                ['Total Outstanding (₹)', f"{total_balance:,.2f}"]
            ]
            t_summary = Table(summary_data, colWidths=[150, 150])
            t_summary.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ]))
            story.append(t_summary)
            story.append(Spacer(1, 0.2 * inch))

            # Invoice table
            if sales_data:
                data = [['Invoice #', 'Customer', 'Date', 'Total (₹)', 'Paid (₹)', 'Status']]
                for inv in sales_data[:50]:  # Limit to 50 rows for PDF
                    data.append([
                        inv.get('invoice_number', ''),
                        inv.get('customer_name', ''),
                        str(inv.get('invoice_date', ''))[:10],
                        f"{float(inv.get('total_amount', 0) or 0):,.2f}",
                        f"{float(inv.get('paid_amount', 0) or 0):,.2f}",
                        inv.get('status', '')
                    ])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (3, 0), (4, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('FONTSIZE', (0, 0), (-1, -1), 9),
                ]))
                story.append(table)
            else:
                story.append(Paragraph("No sales data available.", styles['Normal']))

            doc.build(story)
            buffer.seek(0)

            filename = f"sales_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            return send_file(
                buffer,
                download_name=filename,
                as_attachment=True,
                mimetype='application/pdf'
            )

        except ImportError:
            flash('PDF export requires reportlab. Run: pip install reportlab', 'warning')
            return redirect(url_for('main.sales_reports', date_from=date_from, date_to=date_to))

        except Exception as e:
            print(f"PDF export error: {e}")
            traceback.print_exc()
            flash('Error generating PDF. Check terminal.', 'danger')
            return redirect(url_for('main.sales_reports', date_from=date_from, date_to=date_to))

    else:
        flash('Invalid export format.', 'danger')
        return redirect(url_for('main.sales_reports', date_from=date_from, date_to=date_to))        
@bp.route('/reports/purchase')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def purchase_reports():
    """Purchase Reports - HTML view & export redirect"""
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    supplier_id = request.args.get('supplier_id', '')
    status = request.args.get('status', '')
    export_format = request.args.get('export')

    # If export is requested, redirect to export route
    if export_format:
        url = url_for('main.export_purchase', format=export_format)
        return redirect(f"{url}?date_from={date_from}&date_to={date_to}&supplier_id={supplier_id}&status={status}")

    # Otherwise render HTML page
    query = '''
        SELECT po.*, s.supplier_name, s.supplier_code, s.supplier_type,
               u.name as created_by_name
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id = s.id
        LEFT JOIN users u ON po.created_by = u.id
        WHERE 1=1
    '''
    params = []
    if date_from:
        query += " AND po.po_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND po.po_date <= ?"
        params.append(date_to)
    if supplier_id:
        query += " AND po.supplier_id = ?"
        params.append(int(supplier_id))
    if status:
        query += " AND po.status = ?"
        params.append(status)
    query += " ORDER BY po.po_date DESC"

    purchase_data = db.execute_query(query, tuple(params)) or []

    # Calculate summary
    total_purchases = 0.0
    paid_amount = 0.0
    for order in purchase_data:
        total_purchases += float(order.get('total_amount', 0) or 0)
        paid_amount += float(order.get('paid_amount', 0) or 0)
    pending_amount = total_purchases - paid_amount

    # Get filters for dropdowns
    suppliers = db.execute_query('''
        SELECT id, supplier_name FROM suppliers WHERE status = 'Active'
    ''') or []
    status_options = db.execute_query('''
        SELECT DISTINCT status FROM purchase_orders WHERE status IS NOT NULL
    ''') or []

    return render_template('reports/purchase_reports.html',
                           purchase_data=purchase_data,
                           total_purchases=total_purchases,
                           pending_amount=pending_amount,
                           paid_amount=paid_amount,
                           suppliers=suppliers,
                           status_options=status_options,
                           date_from=date_from,
                           date_to=date_to,
                           selected_supplier=supplier_id,
                           selected_status=status)

@bp.route('/reports/purchase/export/<format>')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def export_purchase(format):
    """Export purchase report as CSV, Excel, or PDF"""
    import io
    import csv
    from datetime import datetime
    import traceback

    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    supplier_id = request.args.get('supplier_id', '')
    status = request.args.get('status', '')

    # Reuse the exact same query as purchase_reports
    query = '''
        SELECT po.*, s.supplier_name, s.supplier_code, s.supplier_type,
               u.name as created_by_name
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id = s.id
        LEFT JOIN users u ON po.created_by = u.id
        WHERE 1=1
    '''
    params = []
    if date_from:
        query += " AND po.po_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND po.po_date <= ?"
        params.append(date_to)
    if supplier_id:
        query += " AND po.supplier_id = ?"
        params.append(int(supplier_id))
    if status:
        query += " AND po.status = ?"
        params.append(status)
    query += " ORDER BY po.po_date DESC"

    purchase_data = db.execute_query(query, tuple(params)) or []

    # ========== CSV EXPORT ==========
    if format == 'csv':
        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow(['PURCHASE REPORT – TRADEFLOW PRO'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Date Range', f"{date_from} to {date_to}" if date_from or date_to else 'All Dates'])
        if supplier_id:
            writer.writerow(['Supplier', f"ID: {supplier_id}"])
        if status:
            writer.writerow(['Status', status])
        writer.writerow([])
        writer.writerow(['PO #', 'Date', 'Supplier', 'Total (₹)', 'Paid (₹)', 'Balance (₹)', 'Status', 'Delivery Date'])

        for po in purchase_data:
            total = float(po.get('total_amount', 0) or 0)
            paid = float(po.get('paid_amount', 0) or 0)
            writer.writerow([
                po.get('po_number', ''),
                str(po.get('po_date', ''))[:10],
                po.get('supplier_name', ''),
                f"{total:,.2f}",
                f"{paid:,.2f}",
                f"{total - paid:,.2f}",
                po.get('status', ''),
                str(po.get('expected_delivery_date', ''))[:10]
            ])

        output.seek(0)
        filename = f"purchase_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            download_name=filename,
            as_attachment=True,
            mimetype='text/csv'
        )

    # ========== EXCEL EXPORT ==========
    elif format == 'excel':
        try:
            import pandas as pd

            data = []
            for po in purchase_data:
                total = float(po.get('total_amount', 0) or 0)
                paid = float(po.get('paid_amount', 0) or 0)
                data.append({
                    'PO Number': po.get('po_number', ''),
                    'Date': str(po.get('po_date', ''))[:10],
                    'Supplier': po.get('supplier_name', ''),
                    'Total (₹)': total,
                    'Paid (₹)': paid,
                    'Balance (₹)': total - paid,
                    'Status': po.get('status', ''),
                    'Expected Delivery': str(po.get('expected_delivery_date', ''))[:10]
                })

            df = pd.DataFrame(data)
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                # Summary
                summary = pd.DataFrame([{
                    'Report Generated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'Date From': date_from or 'All',
                    'Date To': date_to or 'All',
                    'Supplier': supplier_id or 'All',
                    'Status': status or 'All',
                    'Total Orders': len(purchase_data),
                    'Total Purchase (₹)': sum(d['Total (₹)'] for d in data),
                    'Total Paid (₹)': sum(d['Paid (₹)'] for d in data),
                    'Total Outstanding (₹)': sum(d['Balance (₹)'] for d in data)
                }])
                summary.to_excel(writer, sheet_name='Summary', index=False)

                # Details
                if not df.empty:
                    df.to_excel(writer, sheet_name='Purchase Orders', index=False)

            output.seek(0)
            filename = f"purchase_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            return send_file(
                output,
                download_name=filename,
                as_attachment=True,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )

        except ImportError:
            flash('Excel export requires pandas and openpyxl. Run: pip install pandas openpyxl', 'warning')
            return redirect(url_for('main.purchase_reports', date_from=date_from, date_to=date_to,
                                    supplier_id=supplier_id, status=status))

    # ========== PDF EXPORT ==========
    elif format == 'pdf':
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import inch

            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                                    rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=18)
            story = []
            styles = getSampleStyleSheet()

            # Title
            story.append(Paragraph("Purchase Report", styles['Title']))
            story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
            if date_from or date_to:
                story.append(Paragraph(f"Period: {date_from or 'Start'} to {date_to or 'End'}", styles['Normal']))
            if supplier_id:
                story.append(Paragraph(f"Supplier ID: {supplier_id}", styles['Normal']))
            if status:
                story.append(Paragraph(f"Status: {status}", styles['Normal']))
            story.append(Spacer(1, 0.2 * inch))

            # Summary
            total_purchases = sum(float(po.get('total_amount', 0) or 0) for po in purchase_data)
            total_paid = sum(float(po.get('paid_amount', 0) or 0) for po in purchase_data)
            total_balance = total_purchases - total_paid

            summary_data = [
                ['Total Orders', len(purchase_data)],
                ['Total Purchases (₹)', f"{total_purchases:,.2f}"],
                ['Total Paid (₹)', f"{total_paid:,.2f}"],
                ['Total Outstanding (₹)', f"{total_balance:,.2f}"]
            ]
            t_summary = Table(summary_data, colWidths=[150, 150])
            t_summary.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ]))
            story.append(t_summary)
            story.append(Spacer(1, 0.2 * inch))

            # Table
            if purchase_data:
                data = [['PO #', 'Date', 'Supplier', 'Total (₹)', 'Paid (₹)', 'Status', 'Delivery']]
                for po in purchase_data[:50]:
                    data.append([
                        po.get('po_number', ''),
                        str(po.get('po_date', ''))[:10],
                        po.get('supplier_name', ''),
                        f"{float(po.get('total_amount', 0) or 0):,.2f}",
                        f"{float(po.get('paid_amount', 0) or 0):,.2f}",
                        po.get('status', ''),
                        str(po.get('expected_delivery_date', ''))[:10]
                    ])

                table = Table(data, repeatRows=1)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (3, 0), (4, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                ]))
                story.append(table)
            else:
                story.append(Paragraph("No purchase data available.", styles['Normal']))

            doc.build(story)
            buffer.seek(0)

            filename = f"purchase_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            return send_file(
                buffer,
                download_name=filename,
                as_attachment=True,
                mimetype='application/pdf'
            )

        except ImportError:
            flash('PDF export requires reportlab. Run: pip install reportlab', 'warning')
            return redirect(url_for('main.purchase_reports', date_from=date_from, date_to=date_to,
                                    supplier_id=supplier_id, status=status))

    else:
        flash('Invalid export format.', 'danger')
        return redirect(url_for('main.purchase_reports', date_from=date_from, date_to=date_to,
                                supplier_id=supplier_id, status=status))

@bp.route('/reports/purchase/supplier-summary')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def purchase_supplier_summary():
    """Supplier-wise purchase summary"""
    try:
        # Get date filters
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        
        query = '''
            SELECT 
                s.id as supplier_id,
                s.supplier_code,
                s.supplier_name,
                s.supplier_type,
                COUNT(po.id) as order_count,
                SUM(po.total_amount) as total_purchases,
                SUM(COALESCE(po.paid_amount, 0)) as total_paid,
                AVG(DATEDIFF(day, po.po_date, COALESCE(po.delivery_date, GETDATE()))) as avg_delivery_days,
                MIN(po.po_date) as first_order_date,
                MAX(po.po_date) as last_order_date
            FROM suppliers s
            LEFT JOIN purchase_orders po ON s.id = po.supplier_id
            WHERE s.status = 'Active'
        '''
        
        params = []
        
        if date_from:
            query += " AND po.po_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND po.po_date <= ?"
            params.append(date_to)
        
        query += '''
            GROUP BY s.id, s.supplier_code, s.supplier_name, s.supplier_type
            HAVING COUNT(po.id) > 0
            ORDER BY total_purchases DESC
        '''
        
        supplier_summary = db.execute_query(query, tuple(params)) or []
        
        # Calculate totals
        total_summary = {
            'total_suppliers': len(supplier_summary),
            'total_orders': sum(int(s.get('order_count', 0) or 0) for s in supplier_summary),
            'total_purchases': sum(float(s.get('total_purchases', 0) or 0) for s in supplier_summary),
            'total_paid': sum(float(s.get('total_paid', 0) or 0) for s in supplier_summary)
        }
        
        return render_template('reports/purchase_supplier_summary.html',
                             supplier_summary=supplier_summary,
                             total_summary=total_summary,
                             date_from=date_from,
                             date_to=date_to)
        
    except Exception as e:
        print(f"Supplier summary error: {e}")
        flash('Error loading supplier summary.', 'danger')
        return redirect(url_for('main.reports_index'))

@bp.route('/reports/purchase/monthly')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def purchase_monthly_report():
    """Monthly purchase trend report"""
    try:
        year = request.args.get('year', datetime.now().year)
        
        query = '''
            SELECT 
                FORMAT(po.po_date, 'yyyy-MM') as month,
                COUNT(po.id) as order_count,
                SUM(po.total_amount) as total_amount,
                AVG(po.total_amount) as avg_order_value,
                COUNT(DISTINCT po.supplier_id) as unique_suppliers
            FROM purchase_orders po
            WHERE YEAR(po.po_date) = ?
            GROUP BY FORMAT(po.po_date, 'yyyy-MM')
            ORDER BY month
        '''
        
        monthly_data = db.execute_query(query, (year,)) or []
        
        # Prepare data for chart
        months = []
        amounts = []
        counts = []
        
        for data in monthly_data:
            months.append(data['month'])
            amounts.append(float(data['total_amount'] or 0))
            counts.append(int(data['order_count'] or 0))
        
        # Year options
        year_query = '''
            SELECT DISTINCT YEAR(po_date) as year 
            FROM purchase_orders 
            ORDER BY year DESC
        '''
        available_years = [str(y['year']) for y in db.execute_query(year_query) or []]
        
        # Calculate totals
        total_orders = sum(counts)
        total_amount = sum(amounts)
        avg_monthly = total_amount / len(amounts) if amounts else 0
        
        return render_template('reports/purchase_monthly.html',
                             monthly_data=monthly_data,
                             months=months,
                             amounts=amounts,
                             counts=counts,
                             total_orders=total_orders,
                             total_amount=total_amount,
                             avg_monthly=avg_monthly,
                             selected_year=year,
                             available_years=available_years)
        
    except Exception as e:
        print(f"Monthly report error: {e}")
        flash('Error loading monthly purchase report.', 'danger')
        return redirect(url_for('main.reports_index'))

@bp.route('/reports/purchase/pending')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def pending_purchase_report():
    """Pending purchase orders report"""
    try:
        query = '''
            SELECT 
                po.*,
                s.supplier_name,
                s.supplier_code,
                s.phone as supplier_phone,
                s.email as supplier_email,
                DATEDIFF(day, po.po_date, GETDATE()) as days_since_order,
                DATEDIFF(day, GETDATE(), po.expected_delivery_date) as days_until_delivery
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.status IN ('Pending', 'Confirmed', 'Partially Received')
            AND (po.total_amount - COALESCE(po.paid_amount, 0)) > 0
            ORDER BY 
                CASE 
                    WHEN days_until_delivery < 0 THEN 0  -- Overdue
                    WHEN days_until_delivery <= 3 THEN 1  -- Due in 3 days
                    ELSE 2  -- Future
                END,
                po.expected_delivery_date ASC
        '''
        
        pending_orders = db.execute_query(query) or []
        
        # Categorize orders
        overdue = []
        due_soon = []
        future = []
        
        for order in pending_orders:
            days_until = order.get('days_until_delivery', 999)
            if days_until < 0:
                overdue.append(order)
            elif days_until <= 3:
                due_soon.append(order)
            else:
                future.append(order)
        
        # Calculate totals
        total_pending = sum(float(o.get('total_amount', 0) or 0) for o in pending_orders)
        total_paid = sum(float(o.get('paid_amount', 0) or 0) for o in pending_orders)
        total_outstanding = total_pending - total_paid
        
        return render_template('reports/pending_purchases.html',
                             overdue=overdue,
                             due_soon=due_soon,
                             future=future,
                             total_pending=total_pending,
                             total_paid=total_paid,
                             total_outstanding=total_outstanding)
        
    except Exception as e:
        print(f"Pending purchase report error: {e}")
        flash('Error loading pending purchase report.', 'danger')
        return redirect(url_for('main.reports_index'))

@bp.route('/reports/purchase/items')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def purchase_items_report():
    """Purchase order items detailed report"""
    try:
        # Get filters
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        product_category = request.args.get('category', '')
        
        query = '''
            SELECT 
                poi.id as item_id,
                poi.product_name,
                poi.description,
                poi.quantity,
                poi.unit,
                poi.unit_price,
                poi.amount,
                poi.hsn_code,
                p.category,
                po.po_number,
                po.po_date,
                s.supplier_name,
                s.supplier_code
            FROM purchase_order_items poi
            LEFT JOIN purchase_orders po ON poi.po_id = po.id
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            LEFT JOIN products p ON poi.product_id = p.id
            WHERE 1=1
        '''
        
        params = []
        
        if date_from:
            query += " AND po.po_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND po.po_date <= ?"
            params.append(date_to)
        if product_category:
            query += " AND p.category = ?"
            params.append(product_category)
        
        query += " ORDER BY po.po_date DESC, poi.product_name"
        
        items = db.execute_query(query, tuple(params)) or []
        
        # Calculate totals
        total_quantity = sum(float(i.get('quantity', 0) or 0) for i in items)
        total_amount = sum(float(i.get('amount', 0) or 0) for i in items)
        unique_products = len(set(i.get('product_name') for i in items if i.get('product_name')))
        
        # Get categories for filter
        categories = db.execute_query('''
            SELECT DISTINCT category 
            FROM products 
            WHERE category IS NOT NULL AND category != ''
            ORDER BY category
        ''') or []
        
        return render_template('reports/purchase_items.html',
                             items=items,
                             total_quantity=total_quantity,
                             total_amount=total_amount,
                             unique_products=unique_products,
                             categories=categories,
                             date_from=date_from,
                             date_to=date_to,
                             selected_category=product_category)
        
    except Exception as e:
        print(f"Purchase items report error: {e}")
        flash('Error loading purchase items report.', 'danger')
        return redirect(url_for('main.reports_index'))
        
@bp.route('/reports/accounts')
@login_required
@role_required(['Owner', 'Admin', 'Accounts'])
def accounts_reports():
    """Accounts Reports - Outstanding receivables and payables (with exports)"""
    import io
    import csv
    from datetime import datetime
    import traceback
    import re

    try:
        export_format = request.args.get('export')

        # ========== RECEIVABLES (any unpaid invoice, excluding Draft/Cancelled) ==========
        receivables_query = """
            SELECT 
                c.customer_code,
                c.customer_name,
                c.customer_type,
                SUM(si.total_amount - COALESCE(si.paid_amount, 0)) as outstanding_amount,
                COUNT(si.id) as pending_invoices
            FROM customers c
            LEFT JOIN sales_invoices si ON c.id = si.customer_id
            WHERE si.status NOT IN ('Draft', 'Cancelled')
              AND si.total_amount > COALESCE(si.paid_amount, 0)
            GROUP BY c.customer_code, c.customer_name, c.customer_type
            HAVING SUM(si.total_amount - COALESCE(si.paid_amount, 0)) > 0
            ORDER BY outstanding_amount DESC
        """
        receivables = db.execute_query(receivables_query) or []
        total_receivables = sum(float(item.get('outstanding_amount', 0) or 0) for item in receivables)

        # ========== PAYABLES (any unpaid purchase order, excluding Draft/Cancelled) ==========
        payables_query = """
            SELECT 
                s.supplier_code,
                s.supplier_name,
                s.supplier_type,
                SUM(po.total_amount - COALESCE(po.paid_amount, 0)) as outstanding_amount,
                COUNT(po.id) as pending_orders
            FROM suppliers s
            LEFT JOIN purchase_orders po ON s.id = po.supplier_id
            WHERE po.status NOT IN ('Draft', 'Cancelled')
              AND po.total_amount > COALESCE(po.paid_amount, 0)
            GROUP BY s.supplier_code, s.supplier_name, s.supplier_type
            HAVING SUM(po.total_amount - COALESCE(po.paid_amount, 0)) > 0
            ORDER BY outstanding_amount DESC
        """
        payables = db.execute_query(payables_query) or []
        total_payables = sum(float(item.get('outstanding_amount', 0) or 0) for item in payables)

        # ========== RECENT PAYMENTS (FIXED – uses sort_date for ORDER BY) ==========
        recent_payments_query = """
            SELECT TOP 10
                'Receivable' as type,
                ISNULL(c.customer_name, 'Unknown') as customer_name,
                NULL as supplier_name,
                ISNULL(si.invoice_number, 'N/A') as invoice_number,
                NULL as po_number,
                si.total_amount,
                si.paid_amount,
                si.invoice_date as invoice_date,
                NULL as po_date,
                si.due_date,
                si.invoice_date as sort_date
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.paid_amount > 0
            UNION ALL
            SELECT TOP 10
                'Payable' as type,
                NULL as customer_name,
                ISNULL(s.supplier_name, 'Unknown') as supplier_name,
                NULL as invoice_number,
                ISNULL(po.po_number, 'N/A') as po_number,
                po.total_amount,
                po.paid_amount,
                NULL as invoice_date,
                po.created_at as po_date,
                po.due_date,
                po.created_at as sort_date
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.paid_amount > 0
            ORDER BY sort_date DESC
        """
        recent_payments = db.execute_query(recent_payments_query) or []

        net_position = total_receivables - total_payables

        # ========== CSV EXPORT ==========
        if export_format == 'csv':
            output = io.StringIO()
            writer = csv.writer(output)

            writer.writerow(['ACCOUNTS REPORT – TRADEFLOW PRO'])
            writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
            writer.writerow([])
            writer.writerow(['FINANCIAL SUMMARY'])
            writer.writerow(['Total Receivables', f"₹{total_receivables:,.2f}"])
            writer.writerow(['Total Payables', f"₹{total_payables:,.2f}"])
            writer.writerow(['Net Position', f"₹{net_position:,.2f}"])
            writer.writerow([])

            if receivables:
                writer.writerow(['OUTSTANDING RECEIVABLES'])
                writer.writerow(['Customer Code', 'Customer Name', 'Type', 'Amount Due', 'Pending Invoices'])
                for rec in receivables:
                    writer.writerow([
                        rec.get('customer_code', ''),
                        rec.get('customer_name', ''),
                        rec.get('customer_type', ''),
                        f"₹{float(rec.get('outstanding_amount', 0) or 0):,.2f}",
                        rec.get('pending_invoices', 0)
                    ])
                writer.writerow([])

            if payables:
                writer.writerow(['OUTSTANDING PAYABLES'])
                writer.writerow(['Supplier Code', 'Supplier Name', 'Type', 'Amount Due', 'Pending Orders'])
                for pay in payables:
                    writer.writerow([
                        pay.get('supplier_code', ''),
                        pay.get('supplier_name', ''),
                        pay.get('supplier_type', ''),
                        f"₹{float(pay.get('outstanding_amount', 0) or 0):,.2f}",
                        pay.get('pending_orders', 0)
                    ])

            output.seek(0)
            filename = f"accounts_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            return send_file(
                io.BytesIO(output.getvalue().encode('utf-8')),
                download_name=filename,
                as_attachment=True,
                mimetype='text/csv'
            )

        # ========== EXCEL EXPORT ==========
        elif export_format == 'excel':
            try:
                import pandas as pd

                summary_data = {
                    'Report Generated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'Total Receivables (₹)': total_receivables,
                    'Total Payables (₹)': total_payables,
                    'Net Position (₹)': net_position
                }

                receivables_list = []
                for rec in receivables:
                    receivables_list.append({
                        'Customer Code': rec.get('customer_code', ''),
                        'Customer Name': rec.get('customer_name', ''),
                        'Type': rec.get('customer_type', ''),
                        'Amount Due (₹)': float(rec.get('outstanding_amount', 0) or 0),
                        'Pending Invoices': rec.get('pending_invoices', 0)
                    })

                payables_list = []
                for pay in payables:
                    payables_list.append({
                        'Supplier Code': pay.get('supplier_code', ''),
                        'Supplier Name': pay.get('supplier_name', ''),
                        'Type': pay.get('supplier_type', ''),
                        'Amount Due (₹)': float(pay.get('outstanding_amount', 0) or 0),
                        'Pending Orders': pay.get('pending_orders', 0)
                    })

                output = io.BytesIO()
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    df_summary = pd.DataFrame([summary_data])
                    df_summary.to_excel(writer, sheet_name='Summary', index=False)

                    if receivables_list:
                        df_receivables = pd.DataFrame(receivables_list)
                        df_receivables.to_excel(writer, sheet_name='Receivables', index=False)

                    if payables_list:
                        df_payables = pd.DataFrame(payables_list)
                        df_payables.to_excel(writer, sheet_name='Payables', index=False)

                output.seek(0)
                filename = f"accounts_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                return send_file(
                    output,
                    download_name=filename,
                    as_attachment=True,
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                )

            except ImportError:
                flash('Excel export requires pandas and openpyxl. Run: pip install pandas openpyxl', 'warning')
                return redirect(url_for('main.accounts_reports'))

        # ========== PDF EXPORT ==========
        elif export_format == 'pdf':
            try:
                from reportlab.lib import colors
                from reportlab.lib.pagesizes import letter
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
                from reportlab.lib.styles import getSampleStyleSheet
                from reportlab.lib.units import inch

                buffer = io.BytesIO()
                doc = SimpleDocTemplate(buffer, pagesize=letter,
                                        rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=18)
                story = []
                styles = getSampleStyleSheet()

                story.append(Paragraph("Accounts Report - TradeFlow Pro", styles['Title']))
                story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
                story.append(Spacer(1, 0.2 * inch))

                summary_data = [
                    ['Total Receivables', f"₹{total_receivables:,.2f}"],
                    ['Total Payables', f"₹{total_payables:,.2f}"],
                    ['Net Position', f"₹{net_position:,.2f}"]
                ]
                t_summary = Table(summary_data, colWidths=[150, 150])
                t_summary.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
                    ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ]))
                story.append(t_summary)
                story.append(Spacer(1, 0.2 * inch))

                if receivables:
                    story.append(Paragraph("Outstanding Receivables", styles['Heading2']))
                    rec_data = [['Customer', 'Code', 'Type', 'Amount (₹)', 'Invoices']]
                    for rec in receivables[:20]:
                        rec_data.append([
                            rec.get('customer_name', ''),
                            rec.get('customer_code', ''),
                            rec.get('customer_type', ''),
                            f"{float(rec.get('outstanding_amount', 0) or 0):,.2f}",
                            rec.get('pending_invoices', 0)
                        ])
                    t_rec = Table(rec_data, repeatRows=1)
                    t_rec.setStyle(TableStyle([
                        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                        ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
                        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                        ('FONTSIZE', (0, 0), (-1, -1), 9),
                    ]))
                    story.append(t_rec)
                    story.append(Spacer(1, 0.2 * inch))

                if payables:
                    story.append(Paragraph("Outstanding Payables", styles['Heading2']))
                    pay_data = [['Supplier', 'Code', 'Type', 'Amount (₹)', 'Orders']]
                    for pay in payables[:20]:
                        pay_data.append([
                            pay.get('supplier_name', ''),
                            pay.get('supplier_code', ''),
                            pay.get('supplier_type', ''),
                            f"{float(pay.get('outstanding_amount', 0) or 0):,.2f}",
                            pay.get('pending_orders', 0)
                        ])
                    t_pay = Table(pay_data, repeatRows=1)
                    t_pay.setStyle(t_rec.getStyle())
                    story.append(t_pay)

                doc.build(story)
                buffer.seek(0)

                filename = f"accounts_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                return send_file(
                    buffer,
                    download_name=filename,
                    as_attachment=True,
                    mimetype='application/pdf'
                )

            except ImportError:
                flash('PDF export requires reportlab. Run: pip install reportlab', 'warning')
                return redirect(url_for('main.accounts_reports'))

            except Exception as pdf_error:
                print("PDF Export Error:")
                traceback.print_exc()
                flash('Error generating PDF. Check terminal.', 'danger')
                return redirect(url_for('main.accounts_reports'))

        # ========== HTML PAGE (NO EXPORT) ==========
        return render_template('reports/accounts_reports.html',
                               receivables=receivables,
                               payables=payables,
                               recent_payments=recent_payments,
                               total_receivables=total_receivables,
                               total_payables=total_payables,
                               net_position=net_position)

    except Exception as e:
        print("\n" + "="*80)
        print("❌ ACCOUNTS REPORTS ERROR")
        traceback.print_exc()
        print("="*80)
        flash('Error loading accounts reports. Check terminal.', 'danger')
        return redirect(url_for('main.reports_index'))   
@bp.route('/reports/gst')
@login_required
def gst_reports():
    """GST Reports"""
    try:
        # Get GST summary by month
        gst_summary = db.execute_query('''
            SELECT FORMAT(si.invoice_date, 'yyyy-MM') as month,
                   SUM(si.taxable_amount) as taxable_value,
                   SUM(si.cgst_amount) as cgst,
                   SUM(si.sgst_amount) as sgst,
                   SUM(si.igst_amount) as igst,
                   COUNT(si.id) as invoice_count
            FROM sales_invoices si
            WHERE si.invoice_date >= DATEADD(month, -6, GETDATE())
            GROUP BY FORMAT(si.invoice_date, 'yyyy-MM')
            ORDER BY month DESC
        ''') or []
        
        return render_template('reports/gst_reports.html',
                             gst_summary=gst_summary)
    except Exception as e:
        print(f"GST reports error: {e}")
        flash('Error loading GST reports.', 'danger')
        return redirect(url_for('main.reports_index'))    
# ==================== SALES ROUTES ====================
@bp.route('/sales/invoices')
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def sales_invoices():
    """List all sales invoices"""
    try:
        # Check if user has permission
        roles = db.execute_query('''
            SELECT r.name FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ? AND r.name IN ('Owner', 'Admin', 'Sales')
        ''', (session['user_id'],))
        
        if not roles and 'Owner' not in [r['name'] for r in roles] and 'Admin' not in [r['name'] for r in roles]:
            flash('You do not have permission to access Sales Invoices.', 'danger')
            return redirect(url_for('main.transactions'))
        
        # Get filter parameters
        status_filter = request.args.get('status', '')
        customer_filter = request.args.get('customer', '')
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        
        # Build query
        query = '''
            SELECT si.*, c.customer_name, c.customer_code,
                   u.name as created_by_name
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            LEFT JOIN users u ON si.created_by = u.id
            WHERE 1=1
        '''
        params = []
        
        if status_filter:
            query += " AND si.status = ?"
            params.append(status_filter)
        
        if customer_filter:
            query += " AND si.customer_id = ?"
            params.append(int(customer_filter))
        
        if date_from:
            query += " AND si.invoice_date >= ?"
            params.append(date_from)
        
        if date_to:
            query += " AND si.invoice_date <= ?"
            params.append(date_to)
        
        query += " ORDER BY si.invoice_date DESC, si.created_at DESC"
        
        invoices = db.execute_query(query, tuple(params)) or []
        
        # Get customers for filter dropdown
        customers = db.execute_query('''
            SELECT id, customer_name, customer_code
            FROM customers 
            WHERE status = 'Active'
            ORDER BY customer_name
        ''') or []
        
        return render_template('transactions/sales_invoices.html',
                             invoices=invoices,
                             customers=customers,
                             status_filter=status_filter,
                             customer_filter=customer_filter,
                             date_from=date_from,
                             date_to=date_to)
        
    except Exception as e:
        print(f"Sales invoices list error: {e}")
        flash('Error loading sales invoices.', 'danger')
        return redirect(url_for('main.transactions'))
    
@bp.route('/api/log-action', methods=['POST'])
@login_required
def log_action():
    """Log user actions from JavaScript - FIXED VERSION"""
    try:
        # Handle both JSON and form data
        if request.is_json:
            data = request.get_json()
        else:
            data = request.form
        
        action = data.get('action', '')
        details = data.get('details', '')
        
        # Parse details if it's a JSON string
        details_dict = {}
        if details:
            try:
                details_dict = json.loads(details)
            except:
                details_dict = {'raw_details': details}
        
        # Log to database
        log_activity(
            session['user_id'],
            f"Frontend action: {action}",
            'Frontend',
            details_dict
        )
        
        return {'success': True}
    except Exception as e:
        print(f"Log action error: {e}")
        return {'success': False}, 400
        
@bp.route('/sales/invoices/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def add_sales_invoice():
    """Add new sales invoice - with detailed error logging"""
    from datetime import datetime
    import traceback
    import re

    if request.method == 'POST':
        # ---------- Declare variables used in error handler ----------
        insert_query = None
        params = None
        try:
            # ========== FORM DATA COLLECTION ==========
            print("=== SALES INVOICE FORM DATA ===")
            for key, value in request.form.items():
                print(f"{key}: {value}")
            print("=== END ===")

            customer_id = request.form.get('customer_id')
            invoice_date = request.form.get('invoice_date')
            due_date = request.form.get('due_date')
            notes = request.form.get('notes', '')
            invoice_type = request.form.get('invoice_type', 'Local')
            payment_terms = request.form.get('payment_terms', '')
            currency = request.form.get('currency', 'INR')

            # Shipping information
            document_type = request.form.get('document_type', 'Commercial')
            shipping_terms = request.form.get('shipping_terms', 'FOB')
            transport_mode = request.form.get('transport_mode', 'SEA')
            port_of_loading = request.form.get('port_of_loading', '')
            port_of_discharge = request.form.get('port_of_discharge', '')
            lr_awb_number = request.form.get('lr_awb_number', '')
            vehicle_vessel_number = request.form.get('vehicle_vessel_number', '')
            gross_weight = request.form.get('gross_weight', '0')
            net_weight = request.form.get('net_weight', '0')
            shipping_marks = request.form.get('shipping_marks', '')

            # Parse numeric values
            try:
                gross_weight = float(gross_weight) if gross_weight else 0.0
                net_weight = float(net_weight) if net_weight else 0.0
            except:
                gross_weight = 0.0
                net_weight = 0.0

            action = request.form.get('action', 'save_draft')
            print(f"Action received: {action}")

            # Determine status
            if action == 'save_draft':
                status = 'Draft'
            elif action in ('save_send', 'save_print'):
                status = 'Completed'
            else:
                status = 'Draft'

            # Generate invoice number
            import time
            timestamp = int(time.time())
            invoice_number = f"INV-{datetime.now().strftime('%Y%m%d')}-{timestamp % 10000:04d}"

            # Amounts
            total_amount_str = request.form.get('total_amount', '0')
            taxable_amount_str = request.form.get('taxable_amount', '0')
            cgst_amount_str = request.form.get('cgst_amount', '0')
            sgst_amount_str = request.form.get('sgst_amount', '0')
            igst_amount_str = request.form.get('igst_amount', '0')

            try:
                total_amount = float(total_amount_str)
            except:
                total_amount = 0.0
                print(f"Warning: Could not parse total_amount: {total_amount_str}")

            try:
                taxable_amount = float(taxable_amount_str)
            except:
                taxable_amount = 0.0

            try:
                cgst_amount = float(cgst_amount_str)
            except:
                cgst_amount = 0.0

            try:
                sgst_amount = float(sgst_amount_str)
            except:
                sgst_amount = 0.0

            try:
                igst_amount = float(igst_amount_str)
            except:
                igst_amount = 0.0

            tax_amount = cgst_amount + sgst_amount + igst_amount

            print(f"Creating invoice: {invoice_number}, Status: {status}, Total: {total_amount}")

            # ========== INSERT QUERY ==========
            insert_query = '''
                INSERT INTO sales_invoices 
                (invoice_number, customer_id, invoice_date, due_date,
                 total_amount, taxable_amount, tax_amount, cgst_amount, 
                 sgst_amount, igst_amount, status, notes, invoice_type,
                 payment_terms, currency, document_type, shipping_terms,
                 transport_mode, port_of_loading, port_of_discharge,
                 lr_awb_number, vehicle_vessel_number, gross_weight,
                 net_weight, shipping_marks, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
            '''

            params = (
                invoice_number, customer_id, invoice_date, due_date,
                total_amount, taxable_amount, tax_amount, cgst_amount,
                sgst_amount, igst_amount, status, notes, invoice_type,
                payment_terms, currency, document_type, shipping_terms,
                transport_mode, port_of_loading, port_of_discharge,
                lr_awb_number, vehicle_vessel_number, gross_weight,
                net_weight, shipping_marks, session['user_id']
            )

            # ========== EXECUTE ==========
            db.execute_query(insert_query, params)

            # ========== GET INVOICE ID AND INSERT ITEMS ==========
            invoice_result = db.execute_query(
                "SELECT id FROM sales_invoices WHERE invoice_number = ?",
                (invoice_number,)
            )

            if invoice_result:
                invoice_id = invoice_result[0]['id']
                item_count = 0
                for key in request.form.keys():
                    if key.startswith('invoice_item_code_'):
                        item_count += 1
                        # Get item data (including new batch fields)
                        code = request.form.get(f'invoice_item_code_{item_count}', '')
                        name = request.form.get(f'invoice_item_name_{item_count}', '')
                        hsn = request.form.get(f'invoice_item_hsn_{item_count}', '')
                        qty = request.form.get(f'invoice_item_qty_{item_count}', '0')
                        unit = request.form.get(f'invoice_item_unit_{item_count}', 'PCS')
                        price = request.form.get(f'invoice_item_price_{item_count}', '0')
                        tax = request.form.get(f'invoice_item_tax_{item_count}', '0')
                        tax_type = request.form.get(f'invoice_item_tax_type_{item_count}', 'local')
                        desc = request.form.get(f'invoice_item_desc_{item_count}', '')
                        amount = request.form.get(f'invoice_item_amount_{item_count}', '0')
                        cgst = request.form.get(f'invoice_item_cgst_{item_count}', '0')
                        sgst = request.form.get(f'invoice_item_sgst_{item_count}', '0')
                        igst = request.form.get(f'invoice_item_igst_{item_count}', '0')

                        # NEW batch fields
                        batch = request.form.get(f'invoice_item_batch_{item_count}', '')
                        mfg_date = request.form.get(f'invoice_item_mfg_date_{item_count}', '')
                        expiry_date = request.form.get(f'invoice_item_expiry_date_{item_count}', '')
                        net_weight_item = request.form.get(f'invoice_item_net_weight_{item_count}', '0')
                        gross_weight_item = request.form.get(f'invoice_item_gross_weight_{item_count}', '0')

                        # Parse numeric values
                        try:
                            qty = float(qty)
                            price = float(price)
                            tax = float(tax)
                            amount = float(amount)
                            cgst = float(cgst)
                            sgst = float(sgst)
                            igst = float(igst)
                            net_weight_item = float(net_weight_item)
                            gross_weight_item = float(gross_weight_item)
                        except:
                            continue   # skip invalid items

                        # Insert invoice item with new batch fields
                        db.execute_query('''
                            INSERT INTO sales_invoice_items
                            (invoice_id, product_code, product_name, hsn_code,
                             quantity, unit, unit_price, tax_rate, tax_type,
                             description, amount, cgst_amount, sgst_amount,
                             igst_amount, batch_number, mfg_date, expiry_date,
                             net_weight, gross_weight, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
                        ''', (
                            invoice_id, code, name, hsn,
                            qty, unit, price, tax, tax_type,
                            desc, amount, cgst, sgst, igst,
                            batch, mfg_date, expiry_date,
                            net_weight_item, gross_weight_item
                        ))

            flash(f'Sales invoice {invoice_number} created successfully! Status: {status}, Amount: ₹{total_amount:.2f}', 'success')
            return redirect(url_for('main.sales_invoices'))

        except Exception as e:
            print("\n" + "="*80)
            print("❌ DATABASE ERROR – SALES INVOICE INSERT FAILED")
            print("="*80)

            # ---------- SAFELY PRINT QUERY IF DEFINED ----------
            if insert_query:
                print("\n📝 SQL Query (with placeholders):")
                print(insert_query.strip())
            else:
                print("\n📝 SQL Query: (not reached – error occurred before query was built)")

            # ---------- SAFELY PRINT PARAMETERS IF DEFINED ----------
            if params:
                print("\n📦 Parameters (type : value):")
                for i, p in enumerate(params):
                    print(f"    Param {i+1}: {type(p).__name__} = {repr(p)}")
            else:
                print("\n📦 Parameters: (not available)")

            # ---------- PRINT ORIGINAL ERROR ----------
            print("\n❌ Error message:")
            traceback.print_exc()

            # ---------- EXTRACT COLUMN NAME ----------
            error_str = str(e)
            col_match = re.search(r"Invalid column name '([^']+)'", error_str, re.IGNORECASE)
            if col_match:
                column_name = col_match.group(1)
                print(f"\n🔍 Invalid column detected: '{column_name}'")
                print("   Suggestion: Add this column to the table using:")
                print(f"   ALTER TABLE sales_invoices ADD {column_name} [DATA_TYPE] NULL;")
            else:
                table_match = re.search(r"Table '([^']+)' doesn't exist", error_str, re.IGNORECASE)
                if table_match:
                    table_name = table_match.group(1)
                    print(f"\n🔍 Missing table: '{table_name}'")
                else:
                    print("\n🔍 Could not automatically identify the column/table.")

            print("\n" + "="*80)
            flash(f'Error creating sales invoice: {str(e)[:100]}', 'danger')
            # Stay on the form page
            customers = db.execute_query("SELECT id, customer_name, customer_code FROM customers WHERE status='Active' ORDER BY customer_name") or []
            today = datetime.now().strftime('%Y-%m-%d')
            return render_template('transactions/add_sales_invoice.html', customers=customers, today=today)

    # GET request
    customers = db.execute_query("SELECT id, customer_name, customer_code FROM customers WHERE status='Active' ORDER BY customer_name") or []
    today = datetime.now().strftime('%Y-%m-%d')
    return render_template('transactions/add_sales_invoice.html', customers=customers, today=today)

@bp.route('/sales/invoices/save-items/<invoice_number>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def save_invoice_items(invoice_number):
    """Save invoice items and update total amount"""
    try:
        # Get invoice ID first
        invoice_result = db.execute_query(
            "SELECT id FROM sales_invoices WHERE invoice_number = ?",
            (invoice_number,)
        )
        
        if not invoice_result:
            flash('Invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))
        
        invoice_id = invoice_result[0]['id']
        
        # Get form data
        data = request.get_json() if request.is_json else request.form
        print(f"Received data for invoice {invoice_number}: {data}")
        
        # Get items data
        items = []
        if request.is_json:
            # JSON format (from AJAX)
            items = data.get('items', [])
            subtotal = float(data.get('subtotal', 0))
            tax_amount = float(data.get('tax_amount', 0))
            total_amount = float(data.get('total_amount', 0))
        else:
            # Form format
            item_count = int(data.get('item_count', 0))
            subtotal = float(data.get('subtotal', 0))
            tax_amount = float(data.get('tax_amount', 0))
            total_amount = float(data.get('total_amount', 0))
            
            # Extract items from form
            for i in range(1, item_count + 1):
                item = {
                    'product_id': data.get(f'items[{i}][product_id]'),
                    'product_code': data.get(f'items[{i}][product_code]'),
                    'product_name': data.get(f'items[{i}][product_name]'),
                    'quantity': float(data.get(f'items[{i}][quantity]', 0)),
                    'unit_price': float(data.get(f'items[{i}][unit_price]', 0)),
                    'tax_percent': float(data.get(f'items[{i}][tax_percent]', 0))
                }
                if item['product_id']:
                    items.append(item)
        
        print(f"Processing {len(items)} items, Total: {total_amount}")
        
        # Delete existing items
        db.execute_query(
            "DELETE FROM sales_invoice_items WHERE invoice_id = ?",
            (invoice_id,)
        )
        
        # Insert new items
        for item in items:
            db.execute_query('''
                INSERT INTO sales_invoice_items 
                (invoice_id, product_id, product_code, product_name, 
                 quantity, unit_price, tax_percent, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, GETDATE())
            ''', (
                invoice_id,
                item.get('product_id'),
                item.get('product_code'),
                item.get('product_name'),
                item['quantity'],
                item['unit_price'],
                item['tax_percent']
            ))
        
        # Update invoice total
        db.execute_query('''
            UPDATE sales_invoices 
            SET total_amount = ?, 
                subtotal = ?,
                taxable_amount = ?,
                cgst_amount = ?,
                sgst_amount = ?,
                igst_amount = ?,
                tax_amount = ?,
                status = 'Draft',
                updated_at = GETDATE()
            WHERE id = ?
        ''', (
            total_amount,
            subtotal,
            subtotal,  # taxable_amount same as subtotal for now
            tax_amount/2 if tax_amount > 0 else 0,  # CGST half
            tax_amount/2 if tax_amount > 0 else 0,  # SGST half
            0,  # IGST for local
            tax_amount,
            invoice_id
        ))
        
        # Log activity
        log_activity(
            session['user_id'],
            f'Updated invoice items: {invoice_number}',
            'Sales',
            {'total_amount': total_amount, 'item_count': len(items)}
        )
        
        if request.is_json:
            return {'success': True, 'message': 'Invoice items saved!'}
        else:
            flash(f'Invoice {invoice_number} updated with total: ₹{total_amount:.2f}', 'success')
            return redirect(url_for('main.view_sales_invoice', id=invoice_id))
            
    except Exception as e:
        print(f"Save invoice items error: {e}")
        import traceback
        traceback.print_exc()
        
        if request.is_json:
            return {'success': False, 'error': str(e)}, 400
        else:
            flash(f'Error saving invoice: {str(e)[:100]}', 'danger')
            return redirect(url_for('main.sales_invoices'))    

@bp.route('/purchase/orders/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def view_purchase_order(id):
    """View purchase order details - FIXED VERSION"""
    try:
        orders = db.execute_query('''
            SELECT po.*, s.supplier_name, s.supplier_code
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.id = ?
        ''', (id,))
        
        if not orders:
            flash('Purchase order not found!', 'danger')
            return redirect(url_for('main.purchase_orders'))
        
        order = orders[0]
        
        # Get purchase order items - using correct column name po_id
        items = []
        try:
            items = db.execute_query('''
                SELECT 
                    poi.id,
                    poi.product_name,
                    poi.description,
                    poi.quantity,
                    poi.unit,
                    poi.unit_price,
                    poi.amount,
                    poi.hsn_code
                FROM purchase_order_items poi
                WHERE poi.po_id = ?
                ORDER BY poi.id
            ''', (id,)) or []
        except Exception as e:
            print(f"Error fetching purchase order items: {e}")
            items = []
        
        return render_template('transactions/view_purchase_order.html', 
                             order=order,
                             items=items)
    except Exception as e:
        print(f"View purchase order error: {e}")
        flash('Error loading purchase order.', 'danger')
        return redirect(url_for('main.purchase_orders'))

@bp.route('/sales/invoices/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Sales'])  
def view_sales_invoice(id):
    """View sales invoice details with payment history"""
    try:
        # Get invoice details with customer info
        invoices = db.execute_query('''
            SELECT si.*, c.customer_name, c.customer_code,
                   c.address_line1, c.address_line2, c.city,
                   c.state, c.country, c.postal_code,
                   c.gst_number, c.contact_person, c.email, c.phone
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.id = ?
        ''', (id,))
        
        if not invoices:
            flash('Sales invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))
        
        invoice = invoices[0]
        
        # Get invoice items
        items = db.execute_query('''
            SELECT 
                sii.id,
                sii.product_code,
                sii.product_name,
                sii.hsn_code,
                sii.description,
                sii.quantity,
                sii.unit,
                sii.unit_price,
                sii.amount,
                sii.batch_number,
                sii.mfg_date,
                sii.expiry_date,
                sii.net_weight,
                sii.gross_weight
            FROM sales_invoice_items sii
            WHERE sii.invoice_id = ?
            ORDER BY sii.id
        ''', (id,)) or []
        
        # Get payment receipts for this invoice
        receipts = db.execute_query('''
            SELECT * FROM payment_receipts
            WHERE invoice_id = ?
            ORDER BY receipt_date DESC
        ''', (id,)) or []
        
        return render_template('transactions/view_sales_invoice.html',
                             invoice=invoice,
                             items=items,
                             receipts=receipts)
        
    except Exception as e:
        print(f"View sales invoice error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading sales invoice.', 'danger')
        return redirect(url_for('main.sales_invoices'))    
@bp.route('/sales/invoices/print/<int:id>')
@login_required
def print_sales_invoice(id):
    """Print sales invoice - with all item fields"""
    try:
        copy_for = request.args.get('copy_for', 'customer').lower()
        if copy_for not in ('customer', 'bank', 'customer_clearance'):
            copy_for = 'customer'

        # Get invoice details with customer info
        invoice_result = db.execute_query('''
            SELECT 
                si.id,
                si.invoice_number,
                si.invoice_date,
                si.due_date,
                si.total_amount,
                si.currency,
                si.notes,
                si.payment_terms,
                si.shipping_terms,
                si.transport_mode,
                si.lr_awb_number,
                si.po_reference,
                si.port_of_loading,
                si.port_of_discharge,
                si.freight_charges,
                si.subtotal,
                si.tax_amount,
                c.id as customer_id,
                c.customer_name,
                c.customer_code,
                c.address_line1 as c_address_line1,
                c.address_line2 as c_address_line2,
                c.city as c_city,
                c.state as c_state,
                c.country as c_country,
                c.postal_code as c_postal_code,
                c.gst_number as c_gst_number,
                c.contact_person as c_contact_person,
                c.email as c_email,
                c.phone as c_phone,
                c.customer_type as c_customer_type
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.id = ?
        ''', (id,))
        
        if not invoice_result:
            flash('Sales invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))

        invoice = invoice_result[0]
        
        # Format dates
        for date_field in ['invoice_date', 'due_date']:
            if invoice.get(date_field):
                if hasattr(invoice[date_field], 'strftime'):
                    invoice[f'{date_field}_str'] = invoice[date_field].strftime('%d-%m-%Y')
                else:
                    invoice[f'{date_field}_str'] = str(invoice[date_field])[:10]
            else:
                invoice[f'{date_field}_str'] = ''

        # Get invoice items - NOW INCLUDING BATCH FIELDS
        items_result = db.execute_query('''
            SELECT 
                sii.id,
                sii.hsn_code,
                sii.description,
                sii.quantity,
                sii.unit,
                sii.unit_price,
                sii.amount,
                sii.tax_amount,
                sii.batch_number,
                sii.mfg_date,
                sii.expiry_date,
                sii.net_weight,
                sii.gross_weight
            FROM sales_invoice_items sii
            WHERE sii.invoice_id = ?
            ORDER BY sii.id
        ''', (id,)) or []
        
        items = []
        for item in items_result:
            items.append({
                'id': item.get('id'),
                'description': item.get('description') or '',
                'quantity': float(item.get('quantity') or 0),
                'unit': item.get('unit') or '',
                'unit_price': float(item.get('unit_price') or 0),
                'amount': float(item.get('amount') or 0),
                'hsn_sac_code': item.get('hsn_sac_code') or '',
                'tax_amount': item.get('tax_amount') or 0,
                'batch_number': item.get('batch_number') or '',
                'mfg_date': item.get('mfg_date') or '',
                'expiry_date': item.get('expiry_date') or '',
                'net_weight': item.get('net_weight') or 0,
                'gross_weight': item.get('gross_weight') or 0
            })
        
        # Get company details
        company_result = db.execute_query('''
            SELECT TOP 1 
                company_name,
                address_line1,
                address_line2,
                city,
                state,
                country,
                postal_code,
                gst_number,
                pan_number,
                iec_code,
                bank_name,
                account_number,
                ifsc_code
            FROM companies 
            WHERE status = 'Active'
            ORDER BY id
        ''') or []
        company = company_result[0] if company_result else {}
        
        # Get clearance details if linked
        clearance_result = db.execute_query('''
            SELECT 
                shipping_bill_number,
                bill_of_lading,
                port_of_loading as cc_port_of_loading,
                port_of_discharge as cc_port_of_discharge,
                custom_agent,
                agent_contact,
                agent_email,
                filed_date,
                clearance_date,
                declaration_number,
                vessel_flight_name,
                vessel_flight_number,
                incoterms,
                notes as clearance_notes
            FROM custom_clearances 
            WHERE related_invoice_id = ?
        ''', (id,)) or []
        
        if clearance_result:
            clearance = clearance_result[0]
            invoice['port_of_loading'] = clearance.get('cc_port_of_loading') or invoice.get('port_of_loading')
            invoice['port_of_discharge'] = clearance.get('cc_port_of_discharge') or invoice.get('port_of_discharge')
            invoice['vessel_flight_name'] = clearance.get('vessel_flight_name')
            invoice['vessel_flight_number'] = clearance.get('vessel_flight_number')
            invoice['shipping_bill_number'] = clearance.get('shipping_bill_number')
            invoice['bill_of_lading'] = clearance.get('bill_of_lading')
            invoice['declaration_number'] = clearance.get('declaration_number')
            invoice['custom_agent'] = clearance.get('custom_agent')
            invoice['incoterms'] = clearance.get('incoterms')
            invoice['clearance_notes'] = clearance.get('clearance_notes')
        
        # Calculate totals
        total_quantity = sum(float(item.get('quantity') or 0) for item in items)
        invoice['total_quantity'] = total_quantity
        
        # Calculate tax from items if not in invoice
        if not invoice.get('tax_amount') and items:
            total_tax = sum(float(item.get('tax_amount') or 0) for item in items)
            invoice['tax_amount'] = total_tax
        
        # Simple amount in words
        def amount_in_words(num, currency='INR'):
            try:
                num = float(num)
                if currency == 'USD':
                    return f"U.S. DOLLARS {num:,.2f} ONLY"
                elif currency == 'EUR':
                    return f"EURO {num:,.2f} ONLY"
                else:
                    return f"INDIAN RUPEES {num:,.2f} ONLY"
            except:
                return ""
        
        total_amount = invoice.get('total_amount', 0)
        currency = invoice.get('currency', 'INR')
        invoice['amount_in_words'] = amount_in_words(total_amount, currency)
        
        # For customs copy, add HS code from items
        if copy_for == 'customer_clearance' and items:
            invoice['hs_code'] = items[0].get('hsn_sac_code') or ''
        
        return render_template(
            'transactions/print_sales_invoice.html',
            invoice=invoice,
            items=items,
            company=company,
            copy_for=copy_for
        )
        
    except Exception as e:
        print(f"Print sales invoice error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error loading invoice for print: {str(e)[:100]}', 'danger')
        return redirect(url_for('main.sales_invoices'))        

@bp.route('/sales/invoices/send-email/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])  
def send_sales_invoice_email(id):
    """Send sales invoice via email"""
    if request.method == 'POST':
        try:
            email = request.form.get('email', '').strip()
            subject = request.form.get('subject', 'Your Invoice').strip()
            message = request.form.get('message', '').strip()
            
            if not email:
                flash('Email address is required!', 'danger')
                return redirect(url_for('main.send_sales_invoice_email', id=id))
            
            # Get invoice details
            invoice = db.execute_query('''
                SELECT si.*, c.customer_name, c.email as customer_email
                FROM sales_invoices si
                LEFT JOIN customers c ON si.customer_id = c.id
                WHERE si.id = ?
            ''', (id,))
            
            if not invoice:
                flash('Sales invoice not found!', 'danger')
                return redirect(url_for('main.sales_invoices'))
            
            invoice = invoice[0]
            
            # Here you would integrate with your email service
            # For example, using Flask-Mail or SMTP
            
            # For now, just show a success message
            flash(f'Invoice {invoice["invoice_number"]} sent to {email}', 'success')
            
            # Log the email send
            log_activity(session['user_id'], f'Sent invoice {invoice["invoice_number"]} to {email}', 'Sales')
            
            return redirect(url_for('main.view_sales_invoice', id=id))
            
        except Exception as e:
            print(f"Send email error: {e}")
            flash('Error sending email.', 'danger')
            return redirect(url_for('main.send_sales_invoice_email', id=id))
    
    # GET request - show email form
    try:
        invoice = db.execute_query('''
            SELECT si.*, c.customer_name, c.email as customer_email
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.id = ?
        ''', (id,))
        
        if not invoice:
            flash('Sales invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))
        
        invoice = invoice[0]
        
        default_email = invoice.get('customer_email') or ''
        default_subject = f'Invoice {invoice["invoice_number"]} from Your Company'
        default_message = f'Dear {invoice["customer_name"]},\n\nPlease find attached your invoice {invoice["invoice_number"]} for ₹{invoice["total_amount"]}.\n\nThank you for your business!\n\nBest regards,\nYour Company'
        
        return render_template('transactions/send_invoice_email.html',
                             invoice=invoice,
                             default_email=default_email,
                             default_subject=default_subject,
                             default_message=default_message)
        
    except Exception as e:
        print(f"Load email form error: {e}")
        flash('Error loading email form.', 'danger')
        return redirect(url_for('main.view_sales_invoice', id=id))  

@bp.route('/sales/invoices/items/add/<int:invoice_id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])  
def add_sales_invoice_item(invoice_id):
    """Add item to sales invoice via API"""
    try:
        data = request.get_json()
        
        if not data:
            return {'error': 'No data provided'}, 400
        
        product_code = data.get('product_code', '').strip()
        product_name = data.get('product_name', '').strip()
        hsn_code = data.get('hsn_code', '').strip()
        quantity = float(data.get('quantity', 0))
        unit = data.get('unit', 'PCS')
        unit_price = float(data.get('unit_price', 0))
        tax_rate = float(data.get('tax_rate', 18))
        tax_type = data.get('tax_type', 'local')
        description = data.get('description', '').strip()
        
        # Calculate amounts
        taxable_amount = quantity * unit_price
        tax_amount = (taxable_amount * tax_rate) / 100
        
        # Calculate CGST/SGST/IGST
        cgst = 0
        sgst = 0
        igst = 0
        
        if tax_type == 'local':
            cgst = tax_amount / 2
            sgst = tax_amount / 2
        else:
            igst = tax_amount
        
        total_amount = taxable_amount + tax_amount
        
        # Insert item
        db.execute_query('''
            INSERT INTO sales_invoice_items
            (invoice_id, product_code, product_name, hsn_code,
             quantity, unit, unit_price, tax_rate, tax_type,
             description, amount, cgst_amount, sgst_amount,
             igst_amount, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
        ''', (
            invoice_id, product_code, product_name, hsn_code,
            quantity, unit, unit_price, tax_rate, tax_type,
            description, total_amount, cgst, sgst, igst
        ))
        
        # Update invoice totals
        # (You would need to recalculate the invoice total here)
        
        return {'success': True, 'message': 'Item added successfully'}
        
    except Exception as e:
        print(f"Add invoice item error: {e}")
        return {'error': str(e)}, 500   

@bp.route('/sales/invoices/items/delete/<int:item_id>', methods=['DELETE'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])  
def delete_sales_invoice_item(item_id):
    """Delete item from sales invoice"""
    try:
        # Get item details
        items = db.execute_query('SELECT invoice_id, amount FROM sales_invoice_items WHERE id = ?', (item_id,))
        
        if not items:
            return {'error': 'Item not found'}, 404
        
        item = items[0]
        invoice_id = item['invoice_id']
        
        # Delete item
        db.execute_query('DELETE FROM sales_invoice_items WHERE id = ?', (item_id,))
        
        # Update invoice totals
        # (Recalculate invoice total)
        
        return {'success': True, 'message': 'Item deleted successfully'}
        
    except Exception as e:
        print(f"Delete invoice item error: {e}")
        return {'error': str(e)}, 500   

@bp.route('/api/sales-invoices/stats')
@login_required
def sales_invoices_stats():
    """Get sales invoices statistics for dashboard"""
    try:
        # Get total invoices count
        total_query = "SELECT COUNT(*) as count FROM sales_invoices"
        total_result = db.execute_query(total_query)
        total = total_result[0]['count'] if total_result else 0
        
        # Get today's invoices
        today_query = """
            SELECT COUNT(*) as count 
            FROM sales_invoices 
            WHERE CAST(created_at AS DATE) = CAST(GETDATE() AS DATE)
        """
        today_result = db.execute_query(today_query)
        today = today_result[0]['count'] if today_result else 0
        
        # Get this month's total amount
        month_query = """
            SELECT SUM(total_amount) as total
            FROM sales_invoices 
            WHERE MONTH(created_at) = MONTH(GETDATE()) 
            AND YEAR(created_at) = YEAR(GETDATE())
        """
        month_result = db.execute_query(month_query)
        month_total = float(month_result[0]['total'] or 0) if month_result else 0
        
        # Get status distribution
        status_query = """
            SELECT status, COUNT(*) as count
            FROM sales_invoices
            GROUP BY status
        """
        status_result = db.execute_query(status_query) or []
        
        return {
            'total': total,
            'today': today,
            'month_total': month_total,
            'status_distribution': status_result
        }
        
    except Exception as e:
        print(f"Sales invoices stats error: {e}")
        return {'error': str(e)}, 500          
        
@bp.route('/purchase-orders/print/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])  
def print_purchase_order(id):
    """Print purchase order - with batch details"""
    try:
        # Get purchase order details
        po_result = db.execute_query('''
            SELECT 
                po.id,
                po.po_number,
                po.po_date,
                po.expected_delivery_date,
                po.delivery_date,
                po.total_amount,
                po.currency,
                po.notes,
                po.remarks,
                po.transport_mode,
                po.delivery_address,
                po.payment_terms,
                po.status,
                s.id as supplier_id,
                s.supplier_name,
                s.address_line1 as s_address_line1,
                s.address_line2 as s_address_line2,
                s.city as s_city,
                s.state as s_state,
                s.country as s_country,
                s.postal_code as s_postal_code,
                s.contact_person as s_contact_person,
                s.phone as s_phone,
                s.email as s_email,
                s.gst_number as s_gst_number
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.id = ?
        ''', (id,))
        
        if not po_result:
            flash('Purchase order not found!', 'danger')
            return redirect(url_for('main.purchase_orders'))

        po = po_result[0]
        
        # Format dates
        for date_field in ['po_date', 'expected_delivery_date', 'delivery_date']:
            if po.get(date_field):
                if hasattr(po[date_field], 'strftime'):
                    po[f'{date_field}_str'] = po[date_field].strftime('%d.%m.%Y')
                else:
                    po[f'{date_field}_str'] = str(po[date_field])[:10]
            else:
                po[f'{date_field}_str'] = ''
        
        # Get company details
        company_result = db.execute_query('''
            SELECT TOP 1 
                company_name,
                address_line1,
                address_line2,
                city,
                state,
                country,
                postal_code,
                gst_number,
                pan_number,
                iec_code,
                bank_name,
                account_number,
                ifsc_code,
                swift_code,
                contact_person,
                phone
            FROM companies 
            WHERE status = 'Active'
            ORDER BY id
        ''') or []
        company = company_result[0] if company_result else {}
        
        # Get purchase order items (with batch fields)
        items = []
        try:
            items_result = db.execute_query('''
                SELECT 
                    poi.id,
                    poi.product_name,
                    poi.description,
                    poi.quantity,
                    poi.unit,
                    poi.unit_price,
                    poi.amount,
                    poi.hsn_code,
                    poi.batch_number,
                    poi.mfg_date,
                    poi.expiry_date,
                    poi.net_weight,
                    poi.gross_weight
                FROM purchase_order_items poi
                WHERE poi.po_id = ?
                ORDER BY poi.id
            ''', (id,)) or []
            
            for item in items_result:
                items.append({
                    'id': item.get('id'),
                    'product_name': item.get('product_name') or item.get('description') or '',
                    'description': item.get('description') or '',
                    'quantity': float(item.get('quantity') or 0),
                    'unit': item.get('unit') or '',
                    'unit_price': float(item.get('unit_price') or 0),
                    'amount': float(item.get('amount') or 0),
                    'hsn_code': item.get('hsn_code') or '',
                    'batch_number': item.get('batch_number') or '',
                    'mfg_date': item.get('mfg_date') or '',
                    'expiry_date': item.get('expiry_date') or '',
                    'net_weight': item.get('net_weight') or 0,
                    'gross_weight': item.get('gross_weight') or 0
                })
        except Exception as items_error:
            print(f"Note: Could not fetch purchase order items: {items_error}")
            items = []
        
        # Calculate totals from items if total_amount is 0
        total_amount = float(po.get('total_amount') or 0)
        if total_amount == 0 and items:
            total_amount = sum(item['amount'] for item in items)
        
        po['total_amount_str'] = f"{total_amount:,.2f}" if total_amount else "0.00"
        
        # Calculate GST (assuming 18%)
        gst_amount = total_amount * 0.18
        po['gst_amount'] = f"{gst_amount:,.2f}"
        po['grand_total'] = f"{total_amount + gst_amount:,.2f}"
        
        # Simple amount in words
        def amount_in_words(num):
            try:
                num = float(num)
                return f"₹ {num:,.2f} RUPEES ONLY"
            except:
                return ""
        
        po['amount_in_words'] = amount_in_words(total_amount + gst_amount)
        
        return render_template(
            'transactions/print_purchase_order.html',
            po=po,
            items=items,
            company=company
        )
        
    except Exception as e:
        print(f"Print purchase order error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error loading purchase order for print: {str(e)[:100]}', 'danger')
        return redirect(url_for('main.purchase_orders'))

@bp.route('/proforma-invoices/print/<int:id>')
@login_required
def print_proforma_invoice(id):
    """Print proforma invoice - with all item fields"""
    try:
        # Get invoice details with customer info
        invoice_result = db.execute_query('''
            SELECT 
                si.id,
                si.invoice_number,
                si.invoice_date,
                si.total_amount,
                si.currency,
                si.notes,
                si.payment_terms,
                si.shipping_terms,
                si.transport_mode,
                si.lr_awb_number,
                si.po_reference,
                si.port_of_loading,
                si.port_of_discharge,
                c.id as customer_id,
                c.customer_name,
                c.customer_code,
                c.address_line1 as c_address_line1,
                c.address_line2 as c_address_line2,
                c.city as c_city,
                c.state as c_state,
                c.country as c_country,
                c.postal_code as c_postal_code,
                c.gst_number as c_gst_number,
                c.contact_person as c_contact_person,
                c.email as c_email,
                c.phone as c_phone
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.id = ?
        ''', (id,))
        
        if not invoice_result:
            flash('Invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))

        invoice = invoice_result[0]
        
        # Format date
        if invoice.get('invoice_date'):
            if hasattr(invoice['invoice_date'], 'strftime'):
                invoice['invoice_date_str'] = invoice['invoice_date'].strftime('%d %B %y')
            else:
                invoice['invoice_date_str'] = str(invoice['invoice_date'])[:10]
        else:
            invoice['invoice_date_str'] = ''
        
        # Get invoice items - INCLUDING BATCH FIELDS
        items_result = db.execute_query('''
            SELECT 
                sii.id,
                sii.hsn_code,               -- use hsn_code
                sii.description,
                sii.quantity,
                sii.unit,
                sii.unit_price,
                sii.amount,
                sii.batch_number,
                sii.mfg_date,
                sii.expiry_date,
                sii.net_weight,
                sii.gross_weight
            FROM sales_invoice_items sii
            WHERE sii.invoice_id = ?
            ORDER BY sii.id
        ''', (id,)) or []
        
        items = []
        for item in items_result:
            items.append({
                'id': item.get('id'),
                'description': item.get('description') or '',
                'quantity': float(item.get('quantity') or 0),
                'unit': item.get('unit') or '',
                'unit_price': float(item.get('unit_price') or 0),
                'amount': float(item.get('amount') or 0),
                'hsn_code': item.get('hsn_code') or '',
                'batch_number': item.get('batch_number') or '',
                'mfg_date': item.get('mfg_date') or '',
                'expiry_date': item.get('expiry_date') or '',
                'net_weight': item.get('net_weight') or 0,
                'gross_weight': item.get('gross_weight') or 0
            })
        
        # Get company details
        company_result = db.execute_query('''
            SELECT TOP 1 
                company_name,
                address_line1,
                address_line2,
                city,
                state,
                country,
                postal_code,
                gst_number,
                pan_number,
                iec_code,
                bank_name,
                account_number,
                ifsc_code
            FROM companies 
            WHERE status = 'Active'
            ORDER BY id
        ''') or []
        company = company_result[0] if company_result else {}
        
        # Simple amount in words
        def amount_in_words(num, currency='USD'):
            try:
                num = float(num)
                return f"{currency} {num:,.2f} ONLY"
            except:
                return ""
        
        total_amount = invoice.get('total_amount', 0)
        currency = invoice.get('currency', 'USD')
        invoice['amount_in_words'] = amount_in_words(total_amount, currency)
        
        return render_template(
            'transactions/print_proforma_invoice.html',
            invoice=invoice,
            items=items,
            company=company
        )
        
    except Exception as e:
        print(f"Print proforma invoice error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error loading proforma invoice for print: {str(e)[:100]}', 'danger')
        return redirect(url_for('main.sales_invoices'))
     
@bp.route('/purchase/orders/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])  
def edit_purchase_order(id):
    if request.method == 'POST':
        try:
            # Get all form data
            supplier_id = request.form.get('supplier_id')
            po_date = request.form.get('po_date')
            expected_delivery_date = request.form.get('expected_delivery_date')
            payment_terms = request.form.get('payment_terms')
            currency = request.form.get('currency', 'INR')
            notes = request.form.get('notes', '')
            delivery_address = request.form.get('delivery_address', '')
            delivery_date = request.form.get('delivery_date')
            transport_mode = request.form.get('transport_mode', 'ROAD')
            remarks = request.form.get('remarks', '')
            new_status = request.form.get('status', 'Draft')
            
            # Get total amount from form
            total_amount_str = request.form.get('total_amount', '0')
            try:
                total_amount = float(total_amount_str)
            except:
                total_amount = 0.0

            # Fetch current paid_amount from database
            current = db.execute_query('SELECT paid_amount FROM purchase_orders WHERE id = ?', (id,))
            if not current:
                flash('Purchase order not found!', 'danger')
                return redirect(url_for('main.purchase_orders'))
            paid = float(current[0]['paid_amount'] or 0)

            # Validation: cannot set status to 'Paid' if paid_amount < total_amount
            if new_status == 'Paid' and paid < total_amount - 0.01:
                flash('Cannot set status to Paid because the paid amount is less than the total amount.', 'danger')
                return redirect(url_for('main.edit_purchase_order', id=id))

            # Update all columns (do NOT update paid_amount here)
            db.execute_query('''
                UPDATE purchase_orders 
                SET supplier_id = ?, po_date = ?, expected_delivery_date = ?,
                    payment_terms = ?, currency = ?, status = ?, total_amount = ?,
                    notes = ?, delivery_address = ?, delivery_date = ?,
                    transport_mode = ?, remarks = ?, updated_at = GETDATE()
                WHERE id = ?
            ''', (
                supplier_id, po_date, expected_delivery_date,
                payment_terms, currency, new_status, total_amount,
                notes, delivery_address, delivery_date,
                transport_mode, remarks, id
            ))

            flash('Purchase order updated successfully!', 'success')
            return redirect(url_for('main.purchase_orders'))
            
        except Exception as e:
            print(f"Edit purchase order error: {e}")
            import traceback
            traceback.print_exc()
            flash('Error updating purchase order.', 'danger')
    
    # GET request - load order data and items
    try:
        orders = db.execute_query('''
            SELECT * FROM purchase_orders WHERE id = ?
        ''', (id,))
        
        if not orders:
            flash('Purchase order not found!', 'danger')
            return redirect(url_for('main.purchase_orders'))
        
        order = orders[0]
        
        # Fetch order items
        items = db.execute_query('''
            SELECT 
                id, product_name, batch_number, quantity, unit, unit_price, amount
            FROM purchase_order_items
            WHERE po_id = ?
            ORDER BY id
        ''', (id,)) or []
        
        suppliers = db.execute_query("SELECT id, supplier_name FROM suppliers WHERE status='Active' ORDER BY supplier_name") or []
        
        return render_template('transactions/edit_purchase_order.html', 
                             order=order, 
                             suppliers=suppliers,
                             items=items)
    except Exception as e:
        print(f"Load purchase order error: {e}")
        flash('Error loading purchase order data.', 'danger')
        return redirect(url_for('main.purchase_orders'))

@bp.route('/purchase/orders/<int:id>/add-payment', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])  
def add_purchase_payment(id):
    """Record a payment made to a supplier"""
    from datetime import datetime
    try:
        amount = float(request.form.get('amount', 0))
        payment_date = request.form.get('payment_date', datetime.now().strftime('%Y-%m-%d'))
        payment_method = request.form.get('payment_method', '')
        reference_no = request.form.get('reference_no', '')
        notes = request.form.get('notes', '')

        if amount <= 0:
            flash('Payment amount must be greater than zero.', 'danger')
            return redirect(url_for('main.view_purchase_order', id=id))

        order = db.execute_query('SELECT * FROM purchase_orders WHERE id = ?', (id,))
        if not order:
            flash('Purchase order not found.', 'danger')
            return redirect(url_for('main.purchase_orders'))
        order = order[0]

        total = float(order['total_amount'] or 0)
        paid = float(order['paid_amount'] or 0)
        new_paid = paid + amount

        if new_paid > total + 0.01:
            flash('Payment exceeds remaining balance.', 'danger')
            return redirect(url_for('main.view_purchase_order', id=id))

        if abs(new_paid - total) < 0.01:
            status = 'Paid'
        elif new_paid > 0:
            status = 'Partial'
        else:
            status = order['status']

        db.execute_query('''
            UPDATE purchase_orders
            SET paid_amount = ?, status = ?
            WHERE id = ?
        ''', (new_paid, status, id))

        # Optional: insert into a payment_vouchers table if you have one
        flash(f'Payment of ₹{amount:,.2f} recorded successfully.', 'success')
        return redirect(url_for('main.view_purchase_order', id=id))

    except Exception as e:
        print("Error recording purchase payment:", e)
        import traceback
        traceback.print_exc()
        flash('Error recording payment.', 'danger')
        return redirect(url_for('main.view_purchase_order', id=id))

@bp.route('/sales/invoices/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])  
def edit_sales_invoice(id):
    """Edit sales invoice - FIXED VERSION"""
    if request.method == 'POST':
        try:
            print("=" * 60)
            print("EDIT SALES INVOICE - FORM DATA:")
            print("=" * 60)
            
            # Get form data
            customer_id = request.form.get('customer_id')
            invoice_date = request.form.get('invoice_date')
            due_date = request.form.get('due_date')
            invoice_type = request.form.get('invoice_type', 'Commercial')
            payment_terms = request.form.get('payment_terms', '')
            shipping_terms = request.form.get('shipping_terms', '')
            transport_mode = request.form.get('transport_mode', '')
            lr_awb_number = request.form.get('lr_awb_number', '')
            port_of_loading = request.form.get('port_of_loading', '')
            port_of_discharge = request.form.get('port_of_discharge', '')
            currency = request.form.get('currency', 'INR')
            notes = request.form.get('notes', '')
            status = request.form.get('status', 'Draft')
            action = request.form.get('action', 'save_draft')
            
            # Get total amount
            total_amount_str = request.form.get('total_amount', '0')
            try:
                total_amount = float(total_amount_str)
            except:
                total_amount = 0.0
            
            print(f"Updating invoice {id}:")
            print(f"  Customer ID: {customer_id}")
            print(f"  Invoice Type: {invoice_type}")
            print(f"  Status: {status}")
            print(f"  Total Amount: {total_amount}")
            
            # Update sales invoice with correct column names
            db.execute_query('''
                UPDATE sales_invoices 
                SET customer_id = ?, 
                    invoice_date = ?, 
                    due_date = ?,
                    invoice_type = ?, 
                    payment_terms = ?, 
                    shipping_terms = ?,
                    transport_mode = ?,
                    lr_awb_number = ?,
                    port_of_loading = ?,
                    port_of_discharge = ?,
                    currency = ?, 
                    status = ?, 
                    total_amount = ?, 
                    notes = ?
                WHERE id = ?
            ''', (customer_id, invoice_date, due_date, 
                  invoice_type, payment_terms, shipping_terms,
                  transport_mode, lr_awb_number, port_of_loading, port_of_discharge,
                  currency, status, total_amount, notes, id))
            
            print("UPDATE successful!")
            flash(f'Sales invoice updated successfully!', 'success')
            return redirect(url_for('main.sales_invoices'))
            
        except Exception as e:
            print(f"Edit sales invoice error: {e}")
            import traceback
            traceback.print_exc()
            flash(f'Error updating sales invoice: {str(e)[:100]}', 'danger')
    
    # GET request - load invoice data
    try:
        invoices = db.execute_query('''
            SELECT * FROM sales_invoices WHERE id = ?
        ''', (id,))
        
        if not invoices:
            flash('Sales invoice not found!', 'danger')
            return redirect(url_for('main.sales_invoices'))
        
        invoice = invoices[0]
        customers = db.execute_query("SELECT id, customer_name FROM customers WHERE status='Active'") or []
        
        return render_template('transactions/edit_sales_invoice.html', 
                             invoice=invoice, 
                             customers=customers)
    except Exception as e:
        print(f"Load sales invoice error: {e}")
        flash('Error loading sales invoice data.', 'danger')
        return redirect(url_for('main.sales_invoices'))

    # ==================== PURCHASE ROUTES ====================
@bp.route('/purchase/orders')
@login_required
def purchase_orders():
    """Purchase Orders Management"""
    try:
        # Check if user has Purchase role
        roles = db.execute_query('''
            SELECT r.name FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ? AND r.name IN ('Owner', 'Admin', 'Purchase')
        ''', (session['user_id'],))
        
        if not roles and 'Owner' not in [r['name'] for r in roles] and 'Admin' not in [r['name'] for r in roles]:
            flash('You do not have permission to access Purchase Orders.', 'danger')
            return redirect(url_for('main.transactions'))
        
        try:
            # Get purchase orders
            orders = db.execute_query('''
                SELECT po.*, s.supplier_name, u.name as created_by_name
                FROM purchase_orders po
                LEFT JOIN suppliers s ON po.supplier_id = s.id
                LEFT JOIN users u ON po.created_by = u.id
                ORDER BY po.created_at DESC
            ''') or []
        except Exception as table_error:
            print(f"Purchase orders table might not exist: {table_error}")
            orders = []
            flash('Purchase orders table is being set up. You can still create new orders.', 'info')
        
        return render_template('transactions/purchase_orders.html', orders=orders)
    except Exception as e:
        print(f"Purchase orders error: {e}")
        flash('Error loading purchase orders.', 'danger')
        return redirect(url_for('main.transactions'))
@bp.route('/purchase/orders/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase']) 
def add_purchase_order():
    """Add new purchase order - with batch fields and error handling"""
    from datetime import datetime
    import traceback
    import re

    if request.method == 'POST':
        # ---------- Declare variables used in error handler ----------
        insert_query = None
        params = None
        try:
            # ========== FORM DATA COLLECTION ==========
            print("=== PURCHASE ORDER FORM DATA ===")
            for key, value in request.form.items():
                print(f"{key}: {value}")
            print("=== END ===")

            supplier_id = request.form.get('supplier_id')
            po_date = request.form.get('po_date')
            expected_delivery_date = request.form.get('expected_delivery_date')
            payment_terms = request.form.get('payment_terms')
            currency = request.form.get('currency', 'INR')
            notes = request.form.get('notes', '')
            delivery_address = request.form.get('delivery_address', '')
            delivery_date = request.form.get('delivery_date')
            transport_mode = request.form.get('transport_mode', 'ROAD')
            remarks = request.form.get('remarks', '')

            action = request.form.get('action', 'save_draft')
            print(f"Action received: {action}")

            # Determine status
            if action == 'save_draft':
                status = 'Draft'
            elif action in ('save_send', 'save_print'):
                status = 'Sent'
            else:
                status = 'Draft'

            # Generate PO number
            import time
            timestamp = int(time.time())
            po_number = f"PO-{datetime.now().strftime('%Y%m%d')}-{timestamp % 10000:04d}"

            # Total amount (from hidden input)
            total_amount_str = request.form.get('total_amount', '0')
            try:
                total_amount = float(total_amount_str)
            except:
                total_amount = 0.0
                print(f"Warning: Could not parse total_amount: {total_amount_str}")

            print(f"Creating PO: {po_number}, Status: {status}, Total: {total_amount}")

            # ========== INSERT QUERY ==========
            insert_query = '''
                INSERT INTO purchase_orders 
                (po_number, supplier_id, po_date, expected_delivery_date,
                 payment_terms, currency, status, total_amount,
                 notes, delivery_address, delivery_date, transport_mode, remarks,
                 created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
            '''
            params = (
                po_number, supplier_id, po_date, expected_delivery_date,
                payment_terms, currency, status, total_amount,
                notes, delivery_address, delivery_date, transport_mode, remarks,
                session['user_id']
            )

            db.execute_query(insert_query, params)

            # ========== GET PO ID AND INSERT ITEMS ==========
            po_result = db.execute_query(
                "SELECT id FROM purchase_orders WHERE po_number = ?",
                (po_number,)
            )
            if po_result:
                po_id = po_result[0]['id']
                item_count = 0
                for key in request.form.keys():
                    if key.startswith('item_code_'):
                        item_count += 1
                        # Get item data
                        code = request.form.get(f'item_code_{item_count}', '')
                        name = request.form.get(f'item_name_{item_count}', '')
                        hsn = request.form.get(f'item_hsn_{item_count}', '')          # <-- NEW HSN field
                        qty = request.form.get(f'item_qty_{item_count}', '0')
                        unit = request.form.get(f'item_unit_{item_count}', 'PCS')
                        price = request.form.get(f'item_price_{item_count}', '0')
                        tax = request.form.get(f'item_tax_{item_count}', '0')
                        desc = request.form.get(f'item_desc_{item_count}', '')
                        amount = request.form.get(f'item_amount_{item_count}', '0')

                        # Batch fields
                        batch = request.form.get(f'item_batch_{item_count}', '')
                        mfg_date = request.form.get(f'item_mfg_date_{item_count}', '')
                        expiry_date = request.form.get(f'item_expiry_date_{item_count}', '')
                        net_weight = request.form.get(f'item_net_weight_{item_count}', '0')
                        gross_weight = request.form.get(f'item_gross_weight_{item_count}', '0')

                        # Parse numeric values
                        try:
                            qty = float(qty)
                            price = float(price)
                            tax = float(tax)
                            amount = float(amount)
                            net_weight = float(net_weight)
                            gross_weight = float(gross_weight)
                        except:
                            continue   # skip invalid items

                        # Insert item with batch fields and HSN code
                        db.execute_query('''
                            INSERT INTO purchase_order_items
                            (po_id, product_code, product_name, hsn_code, description,
                             quantity, unit, unit_price, tax_percent, amount,
                             batch_number, mfg_date, expiry_date, net_weight, gross_weight,
                             created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
                        ''', (
                            po_id, code, name, hsn, desc,
                            qty, unit, price, tax, amount,
                            batch, mfg_date, expiry_date, net_weight, gross_weight
                        ))

            flash(f'Purchase order {po_number} created successfully! Status: {status}, Amount: ₹{total_amount:.2f}', 'success')
            return redirect(url_for('main.purchase_orders'))

        except Exception as e:
            print("\n" + "="*80)
            print("❌ PURCHASE ORDER ERROR")
            print("="*80)

            if insert_query:
                print("\n📝 SQL Query (with placeholders):")
                print(insert_query.strip())
            else:
                print("\n📝 SQL Query: (not reached)")

            if params:
                print("\n📦 Parameters (type : value):")
                for i, p in enumerate(params):
                    print(f"    Param {i+1}: {type(p).__name__} = {repr(p)}")

            traceback.print_exc()

            # Extract column name if needed
            error_str = str(e)
            col_match = re.search(r"Invalid column name '([^']+)'", error_str, re.IGNORECASE)
            if col_match:
                column = col_match.group(1)
                print(f"\n🔍 Invalid column detected: '{column}'")
                print("   Suggestion: Add this column to the table using:")
                print(f"   ALTER TABLE purchase_orders ADD {column} [DATA_TYPE] NULL;")
            else:
                print("\n🔍 Could not automatically identify the column/table.")

            print("="*80)
            flash(f'Error creating purchase order: {str(e)[:100]}', 'danger')
            # Stay on the form page
            suppliers = db.execute_query("SELECT id, supplier_name FROM suppliers WHERE status='Active' ORDER BY supplier_name") or []
            today = datetime.now().strftime('%Y-%m-%d')
            return render_template('transactions/add_purchase_order.html', suppliers=suppliers, today=today)

    # GET request
    suppliers = db.execute_query("SELECT id, supplier_name FROM suppliers WHERE status='Active' ORDER BY supplier_name") or []
    today = datetime.now().strftime('%Y-%m-%d')
    return render_template('transactions/add_purchase_order.html', suppliers=suppliers, today=today)
    # ==================== CUSTOMS ROUTES ====================
@bp.route('/customs/clearances')
@login_required 
@role_required(['Owner', 'Admin', 'Logistics'])
def customs_clearances():
    try:
        return render_template('customs/clearances.html')
    except Exception as e:
        print(f"Customs clearances error: {e}")
        flash('Error loading customs clearances.', 'danger')
        return redirect(url_for('main.dashboard'))
    

@bp.context_processor
def inject_menu_permissions():
    """Inject menu permissions into all templates"""
    if 'user_id' in session:
        try:
            # Get user roles
            roles = db.execute_query('''
                SELECT r.name 
                FROM roles r
                JOIN user_roles ur ON r.id = ur.role_id
                WHERE ur.user_id = ?
            ''', (session['user_id'],))
            
            role_names = [r['name'] for r in roles] if roles else []
            
            # Set men   u permissions
            menu_permissions = {
                'inventory': 'Owner' in role_names or 'Admin' in role_names or 
                            'Purchase' in role_names or 'Sales' in role_names,
                'employees': 'Owner' in role_names or 'Admin' in role_names,
                'companies': 'Owner' in role_names or 'Admin' in role_names,
                'customers': 'Owner' in role_names or 'Admin' in role_names or 'Sales' in role_names,
                'suppliers': 'Owner' in role_names or 'Admin' in role_names or 'Purchase' in role_names,
                'products': 'Owner' in role_names or 'Admin' in role_names or 'Purchase' in role_names or 'Sales' in role_names,
                'purchase': 'Owner' in role_names or 'Admin' in role_names or 'Purchase' in role_names,
                'sales': 'Owner' in role_names or 'Admin' in role_names or 'Sales' in role_names,
                'logistics': 'Owner' in role_names or 'Admin' in role_names or 'Logistics' in role_names,
                'custom_clearance': 'Owner' in role_names or 'Admin' in role_names or 
                                   'Purchase' in role_names or 'Accounts' in role_names,
                'reports': 'Owner' in role_names or 'Admin' in role_names or 'Accounts' in role_names or 'Sales' in role_names or 'Purchase' in role_names,
            }
            
            return dict(
                menu_permissions=menu_permissions,
                user_roles=role_names
            )
        except Exception as e:
            print(f"Context processor error: {e}")
    
    return dict(
        menu_permissions={},
        user_roles=[]
    )    

# Add this function to your routes.py
def format_clearance_display(clearance):
    """Format custom clearance for display"""
    if not clearance:
        return "No Clearance"
    
    parts = []
    
    # Add clearance type
    if clearance.get('clearance_type'):
        parts.append(clearance['clearance_type'])
    
    # Add reference number
    ref = None
    if clearance.get('shipping_bill_number'):
        ref = f"SB: {clearance['shipping_bill_number']}"
    elif clearance.get('bill_of_entry'):
        ref = f"BOE: {clearance['bill_of_entry']}"
    elif clearance.get('bill_of_lading'):
        ref = f"BOL: {clearance['bill_of_lading']}"
    
    if ref:
        parts.append(ref)
    
    # Add date
    if clearance.get('created_at'):
        try:
            date_str = clearance['created_at'].strftime('%Y-%m-%d')
            parts.append(f"({date_str})")
        except:
            pass
    
    return ' - '.join(parts) if parts else 'Custom Clearance'

# Add this function before your routes
def format_date(value, format='%Y-%m-%d'):
    """Format a date object to string"""
    if value is None:
        return ''
    if isinstance(value, str):
        return value[:10]  # Already a string
    try:
        return value.strftime(format)
    except:
        return str(value)

# Register it as a Jinja2 filter
@bp.app_template_filter('date_format')
def date_format_filter(value, format='%Y-%m-%d'):
    return format_date(value, format)

# ==================== INVENTORY ROUTES ====================
@bp.route('/inventory')
@login_required
def inventory_dashboard():
    """Inventory Dashboard"""
    try:
        # Get inventory summary
        summary = db.execute_query('''
            SELECT 
                COUNT(*) as total_items,
                SUM(CASE WHEN current_stock <= reorder_level THEN 1 ELSE 0 END) as low_stock_items,
                SUM(current_stock * purchase_price) as total_inventory_value,
                SUM(current_stock) as total_quantity
            FROM inventory_items 
            WHERE status = 'Active'
        ''') or [{'total_items': 0, 'low_stock_items': 0, 'total_inventory_value': 0, 'total_quantity': 0}]
        
        # Get low stock items with safe conversion
        low_stock = db.execute_query('''
            SELECT TOP 10 
                id, product_code, product_name, unit,
                current_stock, reorder_level, minimum_stock
            FROM inventory_items 
            WHERE status = 'Active'
            ORDER BY current_stock ASC
        ''') or []
        
        # Convert to float safely
        processed_low_stock = []
        for item in low_stock:
            try:
                # Convert decimal to float
                current_stock = float(item.get('current_stock') or 0)
                reorder_level = float(item.get('reorder_level') or 10)
                minimum_stock = float(item.get('minimum_stock') or 5)
                
                # Only include if it's actually low stock
                if current_stock <= reorder_level:
                    item['current_stock'] = current_stock
                    item['reorder_level'] = reorder_level
                    item['minimum_stock'] = minimum_stock
                    processed_low_stock.append(item)
            except Exception as e:
                print(f"Error processing low stock item: {e}")
                continue
        
        # Get recent stock transactions
        recent_transactions = db.execute_query('''
            SELECT TOP 10 st.*, ii.product_name, ii.product_code
            FROM stock_transactions st
            JOIN inventory_items ii ON st.product_id = ii.id
            ORDER BY st.transaction_date DESC
        ''') or []
        
        # Convert summary values to float
        if summary[0]['total_inventory_value'] is not None:
            summary[0]['total_inventory_value'] = float(summary[0]['total_inventory_value'])
        if summary[0]['total_quantity'] is not None:
            summary[0]['total_quantity'] = float(summary[0]['total_quantity'])
        
        return render_template('inventory/dashboard.html',
                             summary=summary[0],
                             low_stock=processed_low_stock,
                             recent_transactions=recent_transactions)
    except Exception as e:
        print(f"Inventory dashboard error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading inventory dashboard.', 'danger')
        return redirect(url_for('main.dashboard'))        
@bp.route('/inventory/items')
@login_required
def inventory_items_list():
    """List all inventory items"""
    try:
        items = db.execute_query('''
            SELECT ii.*, s.supplier_name,
                   CASE 
                       WHEN ii.current_stock <= ii.minimum_stock THEN 'Critical'
                       WHEN ii.current_stock <= ii.reorder_level THEN 'Low'
                       ELSE 'Normal'
                   END as stock_status
            FROM inventory_items ii
            LEFT JOIN suppliers s ON ii.supplier_id = s.id
            WHERE ii.status = 'Active'
            ORDER BY ii.product_name
        ''') or []
        
        # Convert decimal to float
        for item in items:
            if item['current_stock'] is not None:
                item['current_stock'] = float(item['current_stock'])
            if item['reorder_level'] is not None:
                item['reorder_level'] = float(item['reorder_level'])
            if item['minimum_stock'] is not None:
                item['minimum_stock'] = float(item['minimum_stock'])
            if item['purchase_price'] is not None:
                item['purchase_price'] = float(item['purchase_price'])
            if item['sale_price'] is not None:
                item['sale_price'] = float(item['sale_price'])
        
        return render_template('inventory/items_list.html', items=items)
    except Exception as e:
        print(f"Inventory items error: {e}")
        flash('Error loading inventory items.', 'danger')
        return redirect(url_for('main.inventory_dashboard'))
@bp.route('/inventory/items/add', methods=['GET', 'POST'])
@login_required
def add_inventory_item():
    """Add new inventory item"""
    if request.method == 'POST':
        try:
            # Get form data
            product_code = request.form.get('product_code', '').strip()
            product_name = request.form.get('product_name', '').strip()
            category = request.form.get('category', '').strip()
            brand = request.form.get('brand', '').strip()
            pack_size = request.form.get('pack_size', '').strip()
            hsn_code = request.form.get('hsn_code', '').strip()
            unit = request.form.get('unit', 'PCS')
            weight = request.form.get('weight', '0')
            weight_unit = request.form.get('weight_unit', '')
            expiry_days = request.form.get('expiry_days', '0')
            current_stock = request.form.get('current_stock', '0')
            reorder_level = request.form.get('reorder_level', '10')
            minimum_stock = request.form.get('minimum_stock', '5')
            purchase_price = request.form.get('purchase_price', '0')
            sale_price = request.form.get('sale_price', '0')
            gst_rate = request.form.get('gst_rate', '18')
            supplier_id = request.form.get('supplier_id')
            location = request.form.get('location', '').strip()
            warehouse_section = request.form.get('warehouse_section', '').strip()
            is_fast_moving = 1 if request.form.get('is_fast_moving') else 0
            
            # Convert to appropriate types
            try:
                current_stock = float(current_stock) if current_stock else 0.0
                reorder_level = float(reorder_level) if reorder_level else 10.0
                minimum_stock = float(minimum_stock) if minimum_stock else 5.0
                purchase_price = float(purchase_price) if purchase_price else 0.0
                sale_price = float(sale_price) if sale_price else 0.0
                gst_rate = float(gst_rate) if gst_rate else 18.0
                weight = float(weight) if weight else 0.0
                expiry_days = int(expiry_days) if expiry_days else 0
            except ValueError:
                flash('Invalid numeric values!', 'danger')
                return redirect(url_for('main.add_inventory_item'))
            
            # Check if product code exists
            existing = db.execute_query(
                "SELECT id FROM inventory_items WHERE product_code = ?", 
                (product_code,)
            )
            if existing:
                flash('Product code already exists!', 'danger')
                return redirect(url_for('main.add_inventory_item'))
            
            # Insert inventory item with new fields
            db.execute_query('''
                INSERT INTO inventory_items 
                (product_code, product_name, category, brand, pack_size, 
                 hsn_code, unit, weight, weight_unit, expiry_days,
                 current_stock, reorder_level, minimum_stock, purchase_price,
                 sale_price, gst_rate, supplier_id, location, warehouse_section,
                 is_fast_moving, status, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, GETDATE())
            ''', (product_code, product_name, category, brand, pack_size,
                  hsn_code, unit, weight, weight_unit, expiry_days,
                  current_stock, reorder_level, minimum_stock, purchase_price,
                  sale_price, gst_rate, supplier_id, location, warehouse_section,
                  is_fast_moving, session['user_id']))
            
            flash(f'Inventory item {product_code} added successfully!', 'success')
            return redirect(url_for('main.inventory_items_list'))
            
        except Exception as e:
            print(f"Add inventory item error: {e}")
            import traceback
            traceback.print_exc()
            flash('Error adding inventory item.', 'danger')
    
    # GET request - load suppliers
    suppliers = db.execute_query("SELECT id, supplier_name FROM suppliers WHERE status='Active'") or []
    return render_template('inventory/add_item.html', suppliers=suppliers)

@bp.route('/inventory/items/view/<int:id>')
@login_required
def view_inventory_item(id):
    """View inventory item details"""
    try:
        items = db.execute_query('''
            SELECT ii.*, s.supplier_name, s.supplier_code
            FROM inventory_items ii
            LEFT JOIN suppliers s ON ii.supplier_id = s.id
            WHERE ii.id = ?
        ''', (id,))
        
        if not items:
            flash('Inventory item not found!', 'danger')
            return redirect(url_for('main.inventory_items_list'))
        
        # Get stock transactions for this item
        transactions = db.execute_query('''
            SELECT * FROM stock_transactions 
            WHERE product_id = ?
            ORDER BY transaction_date DESC
        ''', (id,)) or []
        
        return render_template('inventory/view_item.html', 
                             item=items[0], 
                             transactions=transactions)
    except Exception as e:
        print(f"View inventory item error: {e}")
        flash('Error loading inventory item.', 'danger')
        return redirect(url_for('main.inventory_items_list'))

@bp.route('/inventory/stock/adjust', methods=['GET', 'POST'])
@login_required
def adjust_stock():
    """Adjust stock quantity"""
    if request.method == 'POST':
        try:
            product_id = request.form.get('product_id')
            adjustment_type = request.form.get('adjustment_type')  # 'add' or 'remove'
            quantity_str = request.form.get('quantity', '0')
            reason = request.form.get('reason', '').strip()
            notes = request.form.get('notes', '').strip()
            
            # Convert quantity properly
            try:
                quantity = float(quantity_str)
            except ValueError:
                flash('Invalid quantity value!', 'danger')
                return redirect(url_for('main.adjust_stock'))
            
            if quantity <= 0:
                flash('Quantity must be greater than 0!', 'danger')
                return redirect(url_for('main.adjust_stock'))
            
            # Get current stock
            items = db.execute_query(
                'SELECT current_stock, product_name FROM inventory_items WHERE id = ?',
                (product_id,)
            )
            
            if not items:
                flash('Product not found!', 'danger')
                return redirect(url_for('main.adjust_stock'))
            
            current_stock = float(items[0]['current_stock'] or 0)
            product_name = items[0]['product_name']
            
            # Calculate new stock
            if adjustment_type == 'add':
                new_stock = current_stock + quantity
                transaction_type = 'Adjustment-In'
            else:
                new_stock = current_stock - quantity
                if new_stock < 0:
                    flash(f'Cannot remove {quantity} units. Current stock is only {current_stock}', 'danger')
                    return redirect(url_for('main.adjust_stock'))
                transaction_type = 'Adjustment-Out'
            
            # Update inventory
            db.execute_query('''
                UPDATE inventory_items 
                SET current_stock = ?, updated_at = GETDATE()
                WHERE id = ?
            ''', (new_stock, product_id))
            
            # Record stock transaction
            import time
            transaction_number = f"ADJ-{datetime.now().strftime('%Y%m%d')}-{int(time.time()) % 10000:04d}"
            
            db.execute_query('''
                INSERT INTO stock_transactions 
                (transaction_type, transaction_number, product_id, quantity,
                 reference_type, notes, created_by, created_at, transaction_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, GETDATE(), GETDATE())
            ''', (transaction_type, transaction_number, product_id, quantity,
                  'Manual Adjustment', f"{reason}: {notes}", session['user_id']))
            
            flash(f'Stock adjusted for {product_name}. New stock: {new_stock}', 'success')
            return redirect(url_for('main.view_inventory_item', id=product_id))
            
        except Exception as e:
            print(f"Stock adjustment error: {e}")
            flash('Error adjusting stock.', 'danger')
    
    # GET request - load products
    products = db.execute_query('''
        SELECT id, product_code, product_name, current_stock 
        FROM inventory_items 
        WHERE status = 'Active'
        ORDER BY product_name
    ''') or []
    
    return render_template('inventory/adjust_stock.html', products=products)

@bp.route('/inventory/low-stock')
@login_required
def low_stock_report():
    """Low stock report"""
    try:
        # Get all active inventory items
        items = db.execute_query('''
            SELECT 
                ii.id,
                ii.product_code,
                ii.product_name,
                ii.category,
                ii.unit,
                ii.current_stock,
                ii.reorder_level,
                ii.minimum_stock,
                ii.purchase_price,
                ii.sale_price,
                s.supplier_name,
                s.phone as supplier_phone
            FROM inventory_items ii
            LEFT JOIN suppliers s ON ii.supplier_id = s.id
            WHERE ii.status = 'Active'
            ORDER BY ii.product_name
        ''') or []
        
        # Filter for low stock items
        low_stock_items = []
        
        for item in items:
            try:
                # Handle Decimal objects properly
                from decimal import Decimal
                
                # Get values, defaulting to 0 if None
                current_stock = item.get('current_stock')
                reorder_level = item.get('reorder_level')
                minimum_stock = item.get('minimum_stock')
                
                # Convert to float for comparison
                current_stock_float = float(current_stock) if current_stock is not None else 0.0
                reorder_level_float = float(reorder_level) if reorder_level is not None else 0.0
                minimum_stock_float = float(minimum_stock) if minimum_stock is not None else 0.0
                
                # Calculate stock needed
                stock_needed = max(0.0, reorder_level_float - current_stock_float)
                item['stock_needed'] = stock_needed
                
                # Store the float values for template use
                item['current_stock_float'] = current_stock_float
                item['reorder_level_float'] = reorder_level_float
                item['minimum_stock_float'] = minimum_stock_float
                
                # Check if it's low stock
                # Only consider it low stock if reorder_level > 0
                if reorder_level_float > 0 and current_stock_float <= reorder_level_float:
                    low_stock_items.append(item)
                    
            except Exception as e:
                print(f"Error processing item {item.get('product_code', 'Unknown')}: {e}")
                # Add item with default values for debugging
                item['current_stock_float'] = 0.0
                item['reorder_level_float'] = 0.0
                item['minimum_stock_float'] = 0.0
                item['stock_needed'] = 0.0
                low_stock_items.append(item)
        
        # Sort by stock level (lowest first)
        low_stock_items.sort(key=lambda x: x.get('current_stock_float', 0.0))
        
        return render_template('inventory/low_stock_report.html', items=low_stock_items)
        
    except Exception as e:
        print(f"Low stock report error: {e}")
        import traceback
        traceback.print_exc()  # This will show the full error in terminal
        flash('Error loading low stock report. Check terminal for details.', 'danger')
        return redirect(url_for('main.inventory_dashboard'))
                
@bp.route('/inventory/transactions')
@login_required
def stock_transactions_report():
    """Stock transactions report"""
    try:
        # Date filters
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        
        query = '''
            SELECT st.*, ii.product_code, ii.product_name
            FROM stock_transactions st
            JOIN inventory_items ii ON st.product_id = ii.id
            WHERE 1=1
        '''
        params = []
        
        if date_from:
            query += " AND st.transaction_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND st.transaction_date <= ?"
            params.append(date_to)
            
        query += " ORDER BY st.transaction_date DESC"
        
        transactions = db.execute_query(query, tuple(params)) or []
        
        return render_template('inventory/transactions_report.html',
                             transactions=transactions,
                             date_from=date_from,
                             date_to=date_to)
    except Exception as e:
        print(f"Stock transactions error: {e}")
        flash('Error loading stock transactions.', 'danger')
        return redirect(url_for('main.inventory_dashboard'))

# ==================== CUSTOM CLEARANCE MODULE ====================
@bp.route('/custom-clearance')
@login_required
def custom_clearance_dashboard():
    """Custom Clearance Dashboard"""
    try:
        # Get clearance summary - using correct column names
        summary = db.execute_query('''
            SELECT 
                COUNT(*) as total_clearances,
                SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) as pending_clearances,
                SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END) as in_progress_clearances,
                SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) as completed_clearances,
                SUM(custom_duty) as total_duty
            FROM custom_clearances
        ''') or [{'total_clearances': 0, 'pending_clearances': 0, 
                  'in_progress_clearances': 0, 'completed_clearances': 0, 'total_duty': 0}]
        
        # Get recent clearances - using correct column names
        recent_clearances = db.execute_query('''
    SELECT TOP 10 
        cc.id,
        cc.shipping_bill_number as clearance_number,  -- This is the important part
        cc.clearance_type,
        cc.bill_of_entry,
        cc.bill_of_lading,
        cc.port_of_loading,
        cc.port_of_discharge,
        cc.custom_duty,
        cc.igst_amount,
        cc.cess_amount,
        cc.other_charges,
        cc.total_duty_amount,
        cc.status,
        cc.created_at,
        si.invoice_number as sales_invoice,
        po.po_number as purchase_order
    FROM custom_clearances cc
    LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
    LEFT JOIN purchase_orders po ON cc.related_po_id = po.id
    ORDER BY cc.created_at DESC
''') or []
        
        # Get clearance status distribution
        status_distribution = db.execute_query('''
            SELECT status, COUNT(*) as count
            FROM custom_clearances
            GROUP BY status
        ''') or []
        
        return render_template('custom_clearance/dashboard.html',
                             summary=summary[0],
                             recent_clearances=recent_clearances,
                             status_distribution=status_distribution)
    except Exception as e:
        print(f"Custom clearance dashboard error: {e}")
        flash('Error loading custom clearance dashboard.', 'danger')
        return redirect(url_for('main.dashboard'))
    
@bp.route('/custom-clearance/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def add_custom_clearance():
    """Add new custom clearance"""
    if request.method == 'POST':
        try:
            # Get form data
            clearance_type = request.form.get('clearance_type', 'Import')
            declaration_number = request.form.get('declaration_number', '').strip()
            shipping_bill_number = request.form.get('shipping_bill_number', '').strip()
            bill_of_entry = request.form.get('bill_of_entry', '').strip()
            bill_of_lading = request.form.get('bill_of_lading', '').strip()
            port_of_loading = request.form.get('port_of_loading', '').strip()
            port_of_discharge = request.form.get('port_of_discharge', '').strip()
            incoterms = request.form.get('incoterms', '').strip()
            vessel_flight_name = request.form.get('vessel_flight_name', '').strip()
            vessel_flight_number = request.form.get('vessel_flight_number', '').strip()
            
            # Get date fields
            filed_date = request.form.get('arrival_date')
            clearance_date = request.form.get('clearance_date')
            expected_clearance_date = request.form.get('expected_clearance_date')
            
            # Get duty amounts - NEW FIELDS
            custom_duty_str = request.form.get('custom_duty_amount', '0')
            igst_amount_str = request.form.get('igst_amount', '0')
            cess_amount_str = request.form.get('cess_amount', '0')
            other_charges_str = request.form.get('other_charges', '0')
            
            try:
                custom_duty = float(custom_duty_str) if custom_duty_str else 0.0
                igst_amount = float(igst_amount_str) if igst_amount_str else 0.0
                cess_amount = float(cess_amount_str) if cess_amount_str else 0.0
                other_charges = float(other_charges_str) if other_charges_str else 0.0
                total_duty_amount = custom_duty + igst_amount + cess_amount + other_charges
            except ValueError:
                custom_duty = igst_amount = cess_amount = other_charges = total_duty_amount = 0.0
            
            # Custom agent details - NEW: custom_agent_license
            custom_agent = request.form.get('custom_agent_name', '').strip()
            custom_agent_license = request.form.get('custom_agent_license', '').strip()  # NEW
            agent_contact = request.form.get('custom_agent_contact', '').strip()
            agent_email = request.form.get('custom_agent_email', '').strip()
            
            status = request.form.get('status', 'Pending')
            clearance_status = request.form.get('status', 'Pending')
            documents_checklist = ''
            related_invoice_id = request.form.get('invoice_id')
            related_po_id = request.form.get('purchase_order_id')
            notes = request.form.get('notes', '').strip()
            
            # Debug: Print form data
            print("=== FORM DATA ===")
            print(f"Clearance Type: {clearance_type}")
            print(f"Shipping Bill: {shipping_bill_number}")
            print(f"Custom Duty: {custom_duty}")
            print(f"IGST: {igst_amount}")
            print(f"CESS: {cess_amount}")
            print(f"Other Charges: {other_charges}")
            print(f"Total Duty: {total_duty_amount}")
            print(f"Agent License: {custom_agent_license}")
            print("================")
            
            # Insert with NEW columns
            db.execute_query('''
                INSERT INTO custom_clearances 
                (clearance_type, declaration_number, shipping_bill_number, bill_of_entry, bill_of_lading,
                 port_of_loading, port_of_discharge, incoterms, vessel_flight_name, vessel_flight_number,
                 filed_date, clearance_date, expected_clearance_date, 
                 custom_duty, igst_amount, cess_amount, other_charges, total_duty_amount,
                 custom_agent, custom_agent_license, agent_contact, agent_email, 
                 status, clearance_status, documents_checklist,
                 related_invoice_id, related_po_id, notes, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
            ''', (
                clearance_type, declaration_number, shipping_bill_number, bill_of_entry, bill_of_lading,
                port_of_loading, port_of_discharge, incoterms, vessel_flight_name, vessel_flight_number,
                filed_date, clearance_date, expected_clearance_date,
                custom_duty, igst_amount, cess_amount, other_charges, total_duty_amount,
                custom_agent, custom_agent_license, agent_contact, agent_email,
                status, clearance_status, documents_checklist,
                related_invoice_id, related_po_id, notes, session['user_id']
            ))
            
            flash('Custom clearance created successfully!', 'success')
            return redirect(url_for('main.custom_clearance_list'))
            
        except Exception as e:
            print(f"Add custom clearance error: {e}")
            import traceback
            traceback.print_exc()
            flash(f'Error creating custom clearance: {str(e)[:100]}', 'danger')
    
    # GET request - load related data
    sales_invoices = db.execute_query('''
        SELECT id, invoice_number, customer_id, total_amount
        FROM sales_invoices 
        WHERE status != 'Draft'
        ORDER BY invoice_date DESC
    ''') or []
    
    purchase_orders = db.execute_query('''
        SELECT id, po_number, supplier_id, total_amount
        FROM purchase_orders 
        WHERE status != 'Draft'
        ORDER BY po_date DESC
    ''') or []
    
    return render_template('custom_clearance/add_clearance.html',
                         sales_invoices=sales_invoices,
                         purchase_orders=purchase_orders)

@bp.route('/custom-clearance/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def edit_custom_clearance(id):
    """Edit custom clearance"""
    if request.method == 'POST':
        try:
            # Get form data - INCLUDING NEW FIELDS
            clearance_type = request.form.get('clearance_type', 'Import')
            declaration_number = request.form.get('declaration_number', '').strip()
            shipping_bill_number = request.form.get('shipping_bill_number', '').strip()
            bill_of_entry = request.form.get('bill_of_entry', '').strip()
            bill_of_lading = request.form.get('bill_of_lading', '').strip()
            port_of_loading = request.form.get('port_of_loading', '').strip()
            port_of_discharge = request.form.get('port_of_discharge', '').strip()
            incoterms = request.form.get('incoterms', '').strip()
            vessel_flight_name = request.form.get('vessel_flight_name', '').strip()
            vessel_flight_number = request.form.get('vessel_flight_number', '').strip()
            
            # Get date fields
            filed_date = request.form.get('arrival_date')
            clearance_date = request.form.get('clearance_date')
            expected_clearance_date = request.form.get('expected_clearance_date')
            
            # Get duty amounts - NEW FIELDS
            custom_duty_str = request.form.get('custom_duty_amount', '0')
            igst_amount_str = request.form.get('igst_amount', '0')
            cess_amount_str = request.form.get('cess_amount', '0')
            other_charges_str = request.form.get('other_charges', '0')
            
            try:
                custom_duty = float(custom_duty_str) if custom_duty_str else 0.0
                igst_amount = float(igst_amount_str) if igst_amount_str else 0.0
                cess_amount = float(cess_amount_str) if cess_amount_str else 0.0
                other_charges = float(other_charges_str) if other_charges_str else 0.0
                total_duty_amount = custom_duty + igst_amount + cess_amount + other_charges
            except ValueError:
                custom_duty = igst_amount = cess_amount = other_charges = total_duty_amount = 0.0
            
            # Custom agent details - NEW: custom_agent_license
            custom_agent = request.form.get('custom_agent_name', '').strip()
            custom_agent_license = request.form.get('custom_agent_license', '').strip()
            agent_contact = request.form.get('custom_agent_contact', '').strip()
            agent_email = request.form.get('custom_agent_email', '').strip()
            
            status = request.form.get('status', 'Pending')
            clearance_status = request.form.get('status', 'Pending')
            related_invoice_id = request.form.get('invoice_id')
            related_po_id = request.form.get('purchase_order_id')
            notes = request.form.get('notes', '').strip()
            
            # Update with NEW columns
            db.execute_query('''
                UPDATE custom_clearances 
                SET clearance_type = ?, declaration_number = ?, shipping_bill_number = ?, 
                    bill_of_entry = ?, bill_of_lading = ?, port_of_loading = ?, 
                    port_of_discharge = ?, incoterms = ?, vessel_flight_name = ?, 
                    vessel_flight_number = ?, filed_date = ?, clearance_date = ?, 
                    expected_clearance_date = ?, 
                    custom_duty = ?, igst_amount = ?, cess_amount = ?, other_charges = ?, total_duty_amount = ?,
                    custom_agent = ?, custom_agent_license = ?, 
                    agent_contact = ?, agent_email = ?, status = ?, clearance_status = ?,
                    related_invoice_id = ?, related_po_id = ?, notes = ?
                WHERE id = ?
            ''', (
                clearance_type, declaration_number, shipping_bill_number, 
                bill_of_entry, bill_of_lading, port_of_loading, port_of_discharge,
                incoterms, vessel_flight_name, vessel_flight_number, filed_date,
                clearance_date, expected_clearance_date,
                custom_duty, igst_amount, cess_amount, other_charges, total_duty_amount,
                custom_agent, custom_agent_license, agent_contact, agent_email, 
                status, clearance_status, related_invoice_id, related_po_id, notes, id
            ))
            
            flash('Custom clearance updated successfully!', 'success')
            return redirect(url_for('main.view_custom_clearance', id=id))
            
        except Exception as e:
            print(f"Edit custom clearance error: {e}")
            import traceback
            traceback.print_exc()
            flash(f'Error updating clearance: {str(e)[:100]}', 'danger')
    
    # GET request - load clearance data
    try:
        clearances = db.execute_query('''
            SELECT cc.*, 
                   si.invoice_number as sales_invoice_number,
                   c.customer_name as sales_customer_name,
                   po.po_number as purchase_order_number,
                   s.supplier_name as purchase_supplier_name
            FROM custom_clearances cc
            LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            LEFT JOIN purchase_orders po ON cc.related_po_id = po.id
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE cc.id = ?
        ''', (id,))
        
        if not clearances:
            flash('Custom clearance not found!', 'danger')
            return redirect(url_for('main.custom_clearance_list'))
        
        clearance = clearances[0]
        
        # Load related data for dropdowns
        sales_invoices = db.execute_query('''
            SELECT id, invoice_number, customer_id, total_amount
            FROM sales_invoices 
            WHERE status != 'Draft'
            ORDER BY invoice_date DESC
        ''') or []
        
        purchase_orders = db.execute_query('''
            SELECT id, po_number, supplier_id, total_amount
            FROM purchase_orders 
            WHERE status != 'Draft'
            ORDER BY po_date DESC
        ''') or []
        
        return render_template('custom_clearance/edit_clearance.html',
                             clearance=clearance,
                             sales_invoices=sales_invoices,
                             purchase_orders=purchase_orders)
                             
    except Exception as e:
        print(f"Load clearance error: {e}")
        flash('Error loading clearance data.', 'danger')
        return redirect(url_for('main.custom_clearance_list'))

@bp.route('/custom-clearance/view/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def view_custom_clearance(id):
    """View custom clearance details"""
    try:
        clearances = db.execute_query('''
            SELECT cc.*, 
                   si.invoice_number as sales_invoice_number,
                   si.customer_id as sales_customer_id,
                   c.customer_name as sales_customer_name,
                   po.po_number as purchase_order_number,
                   po.supplier_id as purchase_supplier_id,
                   s.supplier_name as purchase_supplier_name
            FROM custom_clearances cc
            LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
            LEFT JOIN customers c ON si.customer_id = c.id
            LEFT JOIN purchase_orders po ON cc.related_po_id = po.id
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE cc.id = ?
        ''', (id,))
        
        if not clearances:
            flash('Custom clearance not found!', 'danger')
            return redirect(url_for('main.custom_clearance_dashboard'))
        
        clearance = clearances[0]
        
        # Get documents
        documents = db.execute_query('''
            SELECT * FROM clearance_documents 
            WHERE clearance_id = ?
            ORDER BY uploaded_date DESC
        ''', (id,)) or []
        
        # Get status history
        status_history = db.execute_query('''
            SELECT csh.*, u.name as updated_by_name
            FROM clearance_status_history csh
            LEFT JOIN users u ON csh.updated_by = u.id
            WHERE clearance_id = ?
            ORDER BY updated_at DESC
        ''', (id,)) or []
        
        return render_template('custom_clearance/view_clearance.html',
                             clearance=clearance,
                             documents=documents,
                             status_history=status_history)
    except Exception as e:
        print(f"View custom clearance error: {e}")
        flash('Error loading custom clearance details.', 'danger')
        return redirect(url_for('main.custom_clearance_dashboard'))
    
@bp.route('/custom-clearance/list')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def custom_clearance_list():
    """List all custom clearances"""
    try:
        # Get filter parameters
        status_filter = request.args.get('status', '')
        clearance_type = request.args.get('type', '')
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        
        query = '''
            SELECT cc.*, 
                   si.invoice_number as sales_invoice,
                   po.po_number as purchase_order
            FROM custom_clearances cc
            LEFT JOIN sales_invoices si ON cc.related_invoice_id = si.id
            LEFT JOIN purchase_orders po ON cc.related_po_id = po.id
            WHERE 1=1
        '''
        params = []
        
        if status_filter:
            query += " AND cc.status = ?"
            params.append(status_filter)
        if clearance_type:
            query += " AND cc.clearance_type = ?"
            params.append(clearance_type)
        if date_from:
            query += " AND cc.created_at >= ?"
            params.append(date_from)
        if date_to:
            query += " AND cc.created_at <= ?"
            params.append(date_to)
        
        query += " ORDER BY cc.created_at DESC"
        
        clearances = db.execute_query(query, tuple(params)) or []
        
        return render_template('custom_clearance/list.html',
                             clearances=clearances,
                             status_filter=status_filter,
                             clearance_type=clearance_type,
                             date_from=date_from,
                             date_to=date_to)
    except Exception as e:
        print(f"Custom clearance list error: {e}")
        flash('Error loading custom clearances.', 'danger')
        return redirect(url_for('main.custom_clearance_dashboard'))
        
@bp.route('/logistics')
@login_required
def logistics_dashboard():
    """Main logistics dashboard - MATCHING YOUR DATABASE SCHEMA"""
    try:
        # Get logistics summary statistics - USING CORRECT COLUMN NAMES
        summary_query = '''
            SELECT 
                COUNT(*) as total_shipments,
                SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) as pending_shipments,
                SUM(CASE WHEN status = 'In Transit' THEN 1 ELSE 0 END) as in_transit_shipments,
                SUM(CASE WHEN status = 'Delivered' THEN 1 ELSE 0 END) as delivered_shipments,
                SUM(CASE WHEN status = 'Delayed' THEN 1 ELSE 0 END) as delayed_shipments,
                ISNULL(SUM(total_cost), 0) as total_freight_cost
            FROM shipments
            WHERE status != 'Cancelled'
        '''
        summary_result = db.execute_query(summary_query)
        summary = summary_result[0] if summary_result else {
            'total_shipments': 0, 'pending_shipments': 0, 'in_transit_shipments': 0,
            'delivered_shipments': 0, 'delayed_shipments': 0, 'total_freight_cost': 0
        }
        
        # Get recent shipments - MATCHING YOUR DATABASE COLUMNS
        recent_shipments_query = '''
            SELECT TOP 10 
                s.*,
                si.invoice_number,
                po.po_number,
                c.customer_name,
                cc.clearance_type
            FROM shipments s
            LEFT JOIN sales_invoices si ON s.invoice_id = si.id
            LEFT JOIN purchase_orders po ON s.po_id = po.id  -- CORRECT: po_id
            LEFT JOIN customers c ON si.customer_id = c.id
            LEFT JOIN custom_clearances cc ON s.clearance_id = cc.id
            ORDER BY s.created_at DESC
        '''
        recent_shipments = db.execute_query(recent_shipments_query) or []
        
        # Get shipments by mode - USING shipment_type column
        by_mode_query = '''
            SELECT 
                shipment_type,
                COUNT(*) as count
            FROM shipments
            WHERE shipment_type IS NOT NULL
            GROUP BY shipment_type
            ORDER BY count DESC
        '''
        by_mode = db.execute_query(by_mode_query) or []
        
        return render_template('logistics/dashboard.html',
                             summary=summary,
                             recent_shipments=recent_shipments,
                             by_mode=by_mode)
                             
    except Exception as e:
        print(f"Logistics dashboard error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading logistics dashboard.', 'danger')
        return redirect(url_for('main.dashboard'))

@bp.route('/logistics/shipments/add', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def add_new_shipment():
    """Add new shipment - FIXED VERSION"""
    if request.method == 'GET':
        try:
            # Get data for dropdowns
            sales_invoices = db.execute_query('''
                SELECT TOP 10 id, invoice_number 
                FROM sales_invoices 
                WHERE status NOT IN ('Draft', 'Cancelled')
                ORDER BY invoice_date DESC
            ''') or []
            
            purchase_orders = db.execute_query('''
                SELECT TOP 10 id, po_number 
                FROM purchase_orders 
                WHERE status NOT IN ('Draft', 'Cancelled')
                ORDER BY po_date DESC
            ''') or []
            
            # FIXED: Correct variable name
            custom_clearances_data = db.execute_query('''
                SELECT TOP 10 id, clearance_type 
                FROM custom_clearances 
                WHERE status NOT IN ('Cancelled')
                ORDER BY created_at DESC
            ''') or []
            
            # Format for display
            for clearance in custom_clearances_data:
                clearance['display_text'] = f"{clearance.get('clearance_type', 'Clearance')} - ID: {clearance.get('id')}"
            
            return render_template('logistics/add_shipment.html',
                                 sales_invoices=sales_invoices,
                                 purchase_orders=purchase_orders,
                                 custom_clearances=custom_clearances_data)  # FIXED: Use correct variable name
                                 
        except Exception as e:
            print(f"Add shipment form error: {e}")
            import traceback
            traceback.print_exc()
            flash('Error loading shipment form.', 'danger')
            return redirect(url_for('main.logistics_dashboard'))
    
    # POST request - create new shipment
    try:
        # Generate shipment number
        import random
        shipment_number = f"SHIP-{datetime.now().strftime('%Y%m%d')}-{random.randint(1000, 9999)}"
        
        # Get form data
        shipment_type = request.form.get('shipment_type', 'Road')
        transport_mode = request.form.get('transport_mode', '')
        
        # Linked documents
        invoice_id = request.form.get('invoice_id') or None
        po_id = request.form.get('purchase_order_id') or None
        clearance_id = request.form.get('clearance_id') or None
        
        # Carrier details
        carrier_name = request.form.get('carrier_name', '')
        carrier_ref_number = request.form.get('carrier_ref_number', '')
        shipping_line = carrier_name  # Using same as carrier
        
        # Locations
        origin_location = request.form.get('origin_location', '')
        destination_location = request.form.get('destination_location', '')
        
        # Validate required fields
        if not origin_location or not destination_location:
            flash('Origin and destination locations are required!', 'danger')
            return redirect(url_for('main.add_new_shipment'))
        
        # Mode-specific details
        container_number = request.form.get('container_number', '')
        container_size = request.form.get('container_size', '')
        container_type = request.form.get('container_type', '')
        seal_number = request.form.get('seal_number', '')
        flight_number = request.form.get('flight_number', '')
        airway_bill_number = request.form.get('airway_bill_number', '')
        awb_bl_number = airway_bill_number  # Map to database column
        vehicle_number = request.form.get('vehicle_number', '')
        lr_number = request.form.get('lr_number', '')
        
        # Dates - FIX: Your database doesn't have estimated_departure/arrival
        # Use shipment_date and expected_delivery_date instead
        shipment_date = request.form.get('estimated_departure')
        expected_delivery_date = request.form.get('estimated_arrival')
        tracking_number = request.form.get('tracking_number', '')
        
        # Package details
        no_of_packages = int(request.form.get('no_of_packages', 1))
        package_type = request.form.get('package_type', '')
        weight = float(request.form.get('weight', 0))
        weight_unit = request.form.get('weight_unit', 'KG')
        volume = float(request.form.get('volume', 0))
        volume_unit = request.form.get('volume_unit', 'CBM')
        
        # Cost details
        freight_cost = float(request.form.get('freight_cost', 0))
        insurance_cost = float(request.form.get('insurance_cost', 0))
        handling_charges = float(request.form.get('handling_charges', 0))
        other_charges = float(request.form.get('other_charges', 0))
        total_cost = freight_cost + insurance_cost + handling_charges + other_charges
        
        # Status and notes
        status = request.form.get('status', 'Pending')
        notes = request.form.get('notes', '')
        
        # FIXED INSERT QUERY - Match your database columns exactly
        # Your database has: shipment_date, expected_delivery_date (NOT estimated_departure/arrival)
        insert_query = '''
            INSERT INTO shipments (
                shipment_number, shipment_type, transport_mode,
                invoice_id, po_id, clearance_id,
                carrier_name, shipping_line,
                container_number, container_size, container_type, seal_number,
                flight_number, awb_bl_number,
                vehicle_number, lr_number,
                shipment_date, expected_delivery_date, tracking_number,
                no_of_packages, package_type, weight, weight_unit, volume, volume_unit,
                freight_cost, insurance_cost, handling_charges, other_charges, total_cost,
                status, notes, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
        '''
        
        # FIXED PARAMETERS - 33 parameters for 33 placeholders
        params = (
            shipment_number, shipment_type, transport_mode,
            invoice_id, po_id, clearance_id,
            carrier_name, shipping_line,
            container_number, container_size, container_type, seal_number,
            flight_number, awb_bl_number,
            vehicle_number, lr_number,
            shipment_date, expected_delivery_date, tracking_number,
            no_of_packages, package_type, weight, weight_unit, volume, volume_unit,
            freight_cost, insurance_cost, handling_charges, other_charges, total_cost,
            status, notes, session.get('user_id', 1)
        )
        
        db.execute_query(insert_query, params)
        
        flash(f'Shipment {shipment_number} created successfully!', 'success')
        return redirect(url_for('main.logistics_dashboard'))
        
    except Exception as e:
        print(f"Add shipment error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error creating shipment. Please check all required fields.', 'danger')
        return redirect(url_for('main.add_new_shipment'))    
@bp.route('/logistics/shipments')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def shipments_list():
    """List shipments - SIMPLIFIED VERSION"""
    try:
        shipments = db.execute_query('SELECT TOP 20 * FROM shipments ORDER BY created_at DESC') or []
        return render_template('logistics/list.html', shipments=shipments)
    except Exception as e:
        print(f"Shipments list error: {e}")
        flash('Error loading shipments.', 'danger')
        return redirect(url_for('main.logistics_dashboard'))

@bp.route('/logistics/shipments/<int:id>')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def view_shipment(id):
    """View shipment details - FIXED VERSION"""
    try:
        # Get shipment details
        shipments = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,)) or []
        
        if not shipments:
            flash('Shipment not found!', 'danger')
            return redirect(url_for('main.logistics_dashboard'))
        
        shipment = shipments[0]
        
        # Get related data for dropdowns
        sales_invoices = db.execute_query('SELECT id, invoice_number FROM sales_invoices') or []
        purchase_orders = db.execute_query('SELECT id, po_number FROM purchase_orders') or []
        custom_clearances = db.execute_query('SELECT id, clearance_type FROM custom_clearances') or []
        
        # Get tracking history - WITH ERROR HANDLING
        tracking_history = []
        try:
            # Try to get from shipment_tracking table
            tracking_history = db.execute_query('''
                SELECT * FROM shipment_tracking 
                WHERE shipment_id = ? 
                ORDER BY id DESC
            ''', (id,)) or []
        except Exception as e:
            print(f"Tracking table error: {e}")
            # Fallback: parse from tracking_updates text field
            if shipment.get('tracking_updates'):
                # Convert text to simple list for display
                tracking_history = [{
                    'location': 'Status Update',
                    'status': shipment.get('status'),
                    'remarks': shipment['tracking_updates'],
                    'event_date': shipment.get('created_at')
                }]
        
        # Get shipment documents - WITH ERROR HANDLING
        shipment_documents = []
        try:
            shipment_documents = db.execute_query('''
                SELECT * FROM shipment_documents 
                WHERE shipment_id = ? 
                ORDER BY id DESC
            ''', (id,)) or []
        except Exception as e:
            print(f"Documents table error: {e}")
            # Try to get POD from pod_url field
            if shipment.get('pod_url'):
                shipment_documents = [{
                    'id': 1,
                    'document_type': 'POD',
                    'document_name': 'Proof of Delivery',
                    'document_path': shipment['pod_url'],
                    'notes': f"POD Received: {shipment.get('pod_received_date')}",
                    'uploaded_date': shipment.get('pod_received_date')
                }]
        
        return render_template('logistics/view.html',
                             shipment=shipment,
                             tracking_history=tracking_history,
                             shipment_documents=shipment_documents,
                             sales_invoices=sales_invoices,
                             purchase_orders=purchase_orders,
                             custom_clearances=custom_clearances)
                             
    except Exception as e:
        print(f"View shipment error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading shipment.', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    
# =============== MISSING ROUTES FOR VIEW.HTML ===============

@bp.route('/logistics/shipments/<int:id>/update-status', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def update_shipment_status(id):
    """Update shipment status - full page form"""
    # Get shipment details
    shipments = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,))
    if not shipments:
        flash('Shipment not found!', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    shipment = shipments[0]
    
    if request.method == 'GET':
        # Show form page
        return render_template('logistics/update_status.html', shipment=shipment)
    
    # POST - process update
    try:
        new_status = request.form.get('status')
        remarks = request.form.get('remarks', '')
        
        # Update shipment status
        db.execute_query('''
            UPDATE shipments 
            SET status = ?, updated_at = GETDATE()
            WHERE id = ?
        ''', (new_status, id))
        
        # Insert into tracking table
        try:
            db.execute_query('''
                INSERT INTO shipment_tracking 
                (shipment_id, location, status, remarks, event_date, created_at)
                VALUES (?, 'System', ?, ?, GETDATE(), GETDATE())
            ''', (id, new_status, remarks))
        except Exception as tracking_error:
            print(f"Tracking insert error: {tracking_error}")
            # Fallback to tracking_updates
            current = db.execute_query('SELECT tracking_updates FROM shipments WHERE id = ?', (id,))
            if current:
                current_text = current[0]['tracking_updates'] or ''
                update_text = f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Status changed to: {new_status}"
                if remarks:
                    update_text += f" - {remarks}"
                update_text += "\n" + current_text
                db.execute_query('UPDATE shipments SET tracking_updates = ? WHERE id = ?', (update_text, id))
        
        flash(f'Shipment status updated to {new_status}!', 'success')
        
    except Exception as e:
        print(f"Update status error: {e}")
        flash('Error updating shipment status.', 'danger')
    
    return redirect(url_for('main.view_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/add-tracking', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def add_tracking_update(id):
    """Add tracking update"""
    try:
        location = request.form.get('location', '')
        status = request.form.get('status', '')
        remarks = request.form.get('remarks', '')
        event_date = request.form.get('event_date', datetime.now().strftime('%Y-%m-%d %H:%M'))
        
        # Try to insert into tracking table if it exists
        try:
            db.execute_query('''
                INSERT INTO shipment_tracking 
                (shipment_id, location, status, remarks, event_date, created_at)
                VALUES (?, ?, ?, ?, ?, GETDATE())
            ''', (id, location, status, remarks, event_date))
        except:
            # Fallback: append to tracking_updates text field
            current = db.execute_query('SELECT tracking_updates FROM shipments WHERE id = ?', (id,))
            if current:
                current_text = current[0]['tracking_updates'] or ''
                update_text = f"[{event_date}] {location} - {status}"
                if remarks:
                    update_text += f": {remarks}"
                update_text += "\n" + current_text
                
                db.execute_query('''
                    UPDATE shipments 
                    SET tracking_updates = ? 
                    WHERE id = ?
                ''', (update_text, id))
        
        flash('Tracking update added successfully!', 'success')
        
    except Exception as e:
        print(f"Add tracking error: {e}")
        flash('Error adding tracking update.', 'danger')
    
    return redirect(url_for('main.view_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/upload-pod', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def upload_pod(id):
    """Upload Proof of Delivery"""
    try:
        # Check if file was uploaded
        if 'pod_file' not in request.files:
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_shipment', id=id))
        
        file = request.files['pod_file']
        
        if file.filename == '':
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_shipment', id=id))
        
        # Get form data
        delivery_date = request.form.get('delivery_date', datetime.now().strftime('%Y-%m-%d'))
        notes = request.form.get('notes', '')
        
        # Update shipment with POD info
        db.execute_query('''
            UPDATE shipments 
            SET pod_received = 1,
                pod_received_date = ?,
                actual_delivery_date = ?,
                status = 'Delivered',
                updated_at = GETDATE()
            WHERE id = ?
        ''', (delivery_date, delivery_date, id))
        
        # Try to save file and add to documents table
        try:
            import os
            from werkzeug.utils import secure_filename
            
            # Create upload directory
            upload_folder = os.path.join('static', 'uploads', 'pod')
            os.makedirs(upload_folder, exist_ok=True)
            
            # Save file
            filename = secure_filename(f"pod_{id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
            filepath = os.path.join(upload_folder, filename)
            file.save(filepath)
            
            # Try to insert into documents table
            try:
                db.execute_query('''
                    INSERT INTO shipment_documents 
                    (shipment_id, document_type, document_name, document_path, notes, uploaded_date)
                    VALUES (?, 'POD', ?, ?, ?, GETDATE())
                ''', (id, file.filename, filepath, notes))
            except:
                # Documents table might not exist - store in pod_url field
                db.execute_query('''
                    UPDATE shipments 
                    SET pod_url = ? 
                    WHERE id = ?
                ''', (filepath, id))
                
        except Exception as file_error:
            print(f"File save error: {file_error}")
        
        flash('Proof of Delivery uploaded successfully!', 'success')
        
    except Exception as e:
        print(f"Upload POD error: {e}")
        flash('Error uploading POD.', 'danger')
    
    return redirect(url_for('main.view_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/upload-document', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def upload_shipment_document(id):
    """Upload shipment document"""
    try:
        if 'document_file' not in request.files:
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_shipment', id=id))
        
        file = request.files['document_file']
        
        if file.filename == '':
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_shipment', id=id))
        
        document_type = request.form.get('document_type', 'Other')
        notes = request.form.get('notes', '')
        
        # Try to save file and add to documents table
        try:
            import os
            from werkzeug.utils import secure_filename
            
            upload_folder = os.path.join('static', 'uploads', 'shipments', str(id))
            os.makedirs(upload_folder, exist_ok=True)
            
            filename = secure_filename(f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
            filepath = os.path.join(upload_folder, filename)
            file.save(filepath)
            
            try:
                db.execute_query('''
                    INSERT INTO shipment_documents 
                    (shipment_id, document_type, document_name, document_path, notes, uploaded_date)
                    VALUES (?, ?, ?, ?, ?, GETDATE())
                ''', (id, document_type, file.filename, filepath, notes))
                
                flash('Document uploaded successfully!', 'success')
            except:
                # Documents table doesn't exist
                flash('Document saved but database table missing. Contact administrator.', 'warning')
                
        except Exception as file_error:
            print(f"File save error: {file_error}")
            flash('Error saving document file.', 'danger')
        
    except Exception as e:
        print(f"Upload document error: {e}")
        flash('Error uploading document.', 'danger')
    
    return redirect(url_for('main.view_shipment', id=id))

from flask_mail import Message
from flask import current_app

@bp.route('/logistics/shipments/<int:id>/send-notification', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def send_shipment_notification(id):
    """Send email notification about shipment status"""
    try:
        # Get shipment details
        shipments = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,))
        if not shipments:
            flash('Shipment not found!', 'danger')
            return redirect(url_for('main.view_shipment', id=id))
        shipment = shipments[0]

        # Check if mail is configured
        mail_ext = current_app.extensions.get('mail')
        if not mail_ext:
            flash('Mail server not configured. Please contact administrator.', 'warning')
            return redirect(url_for('main.view_shipment', id=id))

        # Get recipient email
        recipient_email = None
        recipient_name = "Customer"

        if shipment.get('invoice_id'):
            inv = db.execute_query('''
                SELECT si.invoice_number, c.email, c.customer_name 
                FROM sales_invoices si
                LEFT JOIN customers c ON si.customer_id = c.id
                WHERE si.id = ?
            ''', (shipment['invoice_id'],))
            if inv and inv[0].get('email'):
                recipient_email = inv[0]['email']
                recipient_name = inv[0].get('customer_name', 'Customer')

        elif shipment.get('po_id'):
            po = db.execute_query('''
                SELECT po.po_number, s.email, s.supplier_name 
                FROM purchase_orders po
                LEFT JOIN suppliers s ON po.supplier_id = s.id
                WHERE po.id = ?
            ''', (shipment['po_id'],))
            if po and po[0].get('email'):
                recipient_email = po[0]['email']
                recipient_name = po[0].get('supplier_name', 'Supplier')

        # Fallback to current user's email for testing
        if not recipient_email:
            user = db.execute_query('SELECT email FROM users WHERE id = ?', (session.get('user_id'),))
            recipient_email = user[0]['email'] if user else None

        if not recipient_email:
            flash('No email address found for this shipment.', 'warning')
            return redirect(url_for('main.view_shipment', id=id))

        # Build tracking URL
        tracking_url = url_for('main.track_shipment', 
                              tracking_number=shipment['shipment_number'] or shipment['tracking_number'], 
                              _external=True)

        # Create email message
        from flask_mail import Message
        msg = Message(
            subject=f"Shipment {shipment['shipment_number']} Status Update",
            recipients=[recipient_email]
        )

        # Format dates for email
        ship_date = shipment.get('shipment_date')
        ship_date_str = ship_date.strftime('%d-%b-%Y') if ship_date else 'N/A'
        eta = shipment.get('expected_delivery_date')
        eta_str = eta.strftime('%d-%b-%Y') if eta else 'N/A'

        msg.html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #0066cc;">TradeFlow Pro – Shipment Update</h2>
            <p>Dear {recipient_name},</p>
            <p>Your shipment <strong>{shipment['shipment_number']}</strong> is currently:</p>
            <h3 style="color: {'#28a745' if shipment['status'] == 'Delivered' else '#17a2b8' if shipment['status'] == 'In Transit' else '#ffc107'}; padding: 10px; background: #f8f9fa; border-radius: 5px;">
                {shipment['status']}
            </h3>
            <table style="border-collapse: collapse; width: 100%; margin-top: 20px;">
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2; width: 40%;">Carrier:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{shipment.get('carrier_name', 'N/A')}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2;">Tracking Number:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{shipment.get('tracking_number', 'N/A')}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2;">Origin:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{shipment.get('origin_location', 'N/A')}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2;">Destination:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{shipment.get('destination_location', 'N/A')}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2;">Shipment Date:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{ship_date_str}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; border: 1px solid #ddd; background: #f2f2f2;">Estimated Delivery:</td>
                    <td style="padding: 10px; border: 1px solid #ddd;">{eta_str}</td>
                </tr>
            </table>
            <p style="margin-top: 30px;">
                <a href="{tracking_url}" style="background: #0066cc; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">
                    Track Your Shipment
                </a>
            </p>
            <p style="margin-top: 30px; color: #666; font-size: 0.9em; border-top: 1px solid #ddd; padding-top: 20px;">
                This is an automated message from TradeFlow Pro. Please do not reply to this email.
            </p>
        </div>
        """

        # Send email
        mail_ext.send(msg)
        flash(f'Notification sent to {recipient_email}', 'success')

    except Exception as e:
        print(f"Send notification error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error sending notification. Check mail configuration.', 'danger')

    return redirect(url_for('main.view_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/update-tracking')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def update_tracking(id):
    """Update tracking page - placeholder"""
    flash('Tracking update page coming soon!', 'info')
    return redirect(url_for('main.view_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/print-label')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def print_shipment_label(id):
    """Print shipping label"""
    shipments = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,))
    if not shipments:
        flash('Shipment not found!', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    return render_template('logistics/print_label.html', shipment=shipments[0])


@bp.route('/logistics/shipments/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def edit_shipment(id):
    """Edit shipment - full page form"""
    # Get shipment details
    shipments = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,))
    if not shipments:
        flash('Shipment not found!', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    shipment = shipments[0]
    
    if request.method == 'GET':
        # Get dropdown data
        sales_invoices = db.execute_query('''
            SELECT id, invoice_number FROM sales_invoices 
            WHERE status NOT IN ('Draft', 'Cancelled')
        ''') or []
        
        purchase_orders = db.execute_query('''
            SELECT id, po_number FROM purchase_orders 
            WHERE status NOT IN ('Draft', 'Cancelled')
        ''') or []
        
        custom_clearances = db.execute_query('''
            SELECT id, clearance_type, shipping_bill_number, bill_of_entry, bill_of_lading
            FROM custom_clearances 
            WHERE status NOT IN ('Cancelled')
        ''') or []
        
        # Format display text for clearances
        for cc in custom_clearances:
            ref = cc.get('shipping_bill_number') or cc.get('bill_of_entry') or cc.get('bill_of_lading') or 'No Ref'
            cc['display_text'] = f"{cc['clearance_type']} - {ref}"
        
        return render_template('logistics/edit_shipment.html',
                             shipment=shipment,
                             sales_invoices=sales_invoices,
                             purchase_orders=purchase_orders,
                             custom_clearances=custom_clearances)
    
    # POST - update shipment
    try:
        # Get form data (same as add_shipment)
        shipment_type = request.form.get('shipment_type', 'Road')
        transport_mode = request.form.get('transport_mode', '')
        invoice_id = request.form.get('invoice_id') or None
        po_id = request.form.get('purchase_order_id') or None
        clearance_id = request.form.get('clearance_id') or None
        carrier_name = request.form.get('carrier_name', '')
        carrier_ref_number = request.form.get('carrier_ref_number', '')
        shipping_line = carrier_name
        origin_location = request.form.get('origin_location', '')
        destination_location = request.form.get('destination_location', '')
        
        # Validate required
        if not origin_location or not destination_location:
            flash('Origin and destination are required!', 'danger')
            return redirect(url_for('main.edit_shipment', id=id))
        
        # Mode-specific details
        container_number = request.form.get('container_number', '')
        container_size = request.form.get('container_size', '')
        container_type = request.form.get('container_type', '')
        seal_number = request.form.get('seal_number', '')
        flight_number = request.form.get('flight_number', '')
        airway_bill_number = request.form.get('airway_bill_number', '')
        awb_bl_number = airway_bill_number
        vehicle_number = request.form.get('vehicle_number', '')
        lr_number = request.form.get('lr_number', '')
        
        # Dates
        shipment_date = request.form.get('estimated_departure')
        expected_delivery_date = request.form.get('estimated_arrival')
        tracking_number = request.form.get('tracking_number', '')
        
        # Package
        no_of_packages = int(request.form.get('no_of_packages', 1))
        package_type = request.form.get('package_type', '')
        weight = float(request.form.get('weight', 0))
        weight_unit = request.form.get('weight_unit', 'KG')
        volume = float(request.form.get('volume', 0))
        volume_unit = request.form.get('volume_unit', 'CBM')
        
        # Costs
        freight_cost = float(request.form.get('freight_cost', 0))
        insurance_cost = float(request.form.get('insurance_cost', 0))
        handling_charges = float(request.form.get('handling_charges', 0))
        other_charges = float(request.form.get('other_charges', 0))
        total_cost = freight_cost + insurance_cost + handling_charges + other_charges
        
        # Status & notes
        status = request.form.get('status', 'Pending')
        notes = request.form.get('notes', '')
        
        # Update query
        update_query = '''
            UPDATE shipments SET
                shipment_type = ?, transport_mode = ?,
                invoice_id = ?, po_id = ?, clearance_id = ?,
                carrier_name = ?, shipping_line = ?, carrier_ref_number = ?,
                origin_location = ?, destination_location = ?,
                container_number = ?, container_size = ?, container_type = ?, seal_number = ?,
                flight_number = ?, awb_bl_number = ?,
                vehicle_number = ?, lr_number = ?,
                shipment_date = ?, expected_delivery_date = ?, tracking_number = ?,
                no_of_packages = ?, package_type = ?, weight = ?, weight_unit = ?, volume = ?, volume_unit = ?,
                freight_cost = ?, insurance_cost = ?, handling_charges = ?, other_charges = ?, total_cost = ?,
                status = ?, notes = ?, updated_at = GETDATE()
            WHERE id = ?
        '''
        params = (
            shipment_type, transport_mode,
            invoice_id, po_id, clearance_id,
            carrier_name, shipping_line, carrier_ref_number,
            origin_location, destination_location,
            container_number, container_size, container_type, seal_number,
            flight_number, awb_bl_number,
            vehicle_number, lr_number,
            shipment_date, expected_delivery_date, tracking_number,
            no_of_packages, package_type, weight, weight_unit, volume, volume_unit,
            freight_cost, insurance_cost, handling_charges, other_charges, total_cost,
            status, notes, id
        )
        
        db.execute_query(update_query, params)
        flash(f'Shipment {shipment["shipment_number"]} updated successfully!', 'success')
        return redirect(url_for('main.view_shipment', id=id))
        
    except Exception as e:
        print(f"Edit shipment error: {e}")
        import traceback
        traceback.print_exc()
        flash('Error updating shipment.', 'danger')
        return redirect(url_for('main.edit_shipment', id=id))

@bp.route('/logistics/shipments/<int:id>/print-documents')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def print_shipment_documents(id):
    """Print all shipment documents"""
    shipment = db.execute_query('SELECT * FROM shipments WHERE id = ?', (id,))
    if not shipment:
        flash('Shipment not found!', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    shipment = shipment[0]

    # Get related data
    sales_invoice = None
    purchase_order = None
    if shipment.get('invoice_id'):
        inv = db.execute_query('''
            SELECT si.*, c.customer_name 
            FROM sales_invoices si
            LEFT JOIN customers c ON si.customer_id = c.id
            WHERE si.id = ?
        ''', (shipment['invoice_id'],))
        sales_invoice = inv[0] if inv else None
    if shipment.get('po_id'):
        po = db.execute_query('''
            SELECT po.*, s.supplier_name 
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id = s.id
            WHERE po.id = ?
        ''', (shipment['po_id'],))
        purchase_order = po[0] if po else None

    # Get uploaded documents
    shipment_documents = db.execute_query('''
        SELECT * FROM shipment_documents 
        WHERE shipment_id = ? 
        ORDER BY uploaded_date DESC
    ''', (id,)) or []

    return render_template('logistics/print_documents.html',
                         shipment=shipment,
                         sales_invoice=sales_invoice,
                         purchase_order=purchase_order,
                         shipment_documents=shipment_documents)


@bp.route('/logistics/track/<tracking_number>')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def track_shipment(tracking_number):
    """Track shipment by tracking number"""
    try:
        shipments = db.execute_query('''
            SELECT * FROM shipments 
            WHERE tracking_number = ? OR shipment_number = ?
        ''', (tracking_number, tracking_number)) or []
        
        if not shipments:
            flash(f'No shipment found with tracking: {tracking_number}', 'warning')
            return redirect(url_for('main.logistics_dashboard'))
        
        return render_template('logistics/track_shipment.html', 
                             shipment=shipments[0])
    except Exception as e:
        print(f"Track shipment error: {e}")
        flash('Error tracking shipment.', 'danger')
        return redirect(url_for('main.logistics_dashboard'))
    
@bp.route('/logistics/shipments/<int:id>/track')
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def track_shipment_by_id(id):
    """Track shipment by ID - placeholder"""
    return redirect(url_for('main.track_shipment', tracking_number=id))
 
import os
from werkzeug.utils import secure_filename
from datetime import datetime

@bp.route('/custom-clearance/<int:id>/upload-document', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Logistics'])
def upload_clearance_document(id):
    """Upload document for custom clearance"""
    try:
        # Get form data
        document_type = request.form.get('document_type', '').strip()
        document_notes = request.form.get('document_notes', '').strip()
        
        if not document_type:
            flash('Please select a document type!', 'danger')
            return redirect(url_for('main.view_custom_clearance', id=id))
        
        # Check if file was uploaded
        if 'document_file' not in request.files:
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_custom_clearance', id=id))
        
        file = request.files['document_file']
        
        if file.filename == '':
            flash('No file selected!', 'danger')
            return redirect(url_for('main.view_custom_clearance', id=id))
        
        # Check file extension
        allowed_extensions = {'pdf', 'jpg', 'jpeg', 'png'}
        filename = secure_filename(file.filename)
        file_ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
        
        if file_ext not in allowed_extensions:
            flash('Invalid file type. Allowed: PDF, JPG, PNG', 'danger')
            return redirect(url_for('main.view_custom_clearance', id=id))
        
        # Create upload directory
        upload_dir = os.path.join('app', 'static', 'uploads', 'custom_clearance', str(id))
        os.makedirs(upload_dir, exist_ok=True)
        
        # Generate unique filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        unique_filename = f"{timestamp}_{filename}"
        
        # Save file
        file_path = os.path.join(upload_dir, unique_filename)
        file.save(file_path)
        
        # Save to database
        web_path = f"uploads/custom_clearance/{id}/{unique_filename}"
        
        db.execute_query('''
            INSERT INTO clearance_documents 
            (clearance_id, document_type, document_name, document_path,
             status, notes, uploaded_by, uploaded_date)
            VALUES (?, ?, ?, ?, 'Pending', ?, ?, GETDATE())
        ''', (id, document_type, filename, web_path,
              document_notes, session['user_id']))
        
        flash(f'Document "{filename}" uploaded successfully!', 'success')
        return redirect(url_for('main.view_custom_clearance', id=id))
        
    except Exception as e:
        flash(f'Error uploading document: {str(e)}', 'danger')
        return redirect(url_for('main.view_custom_clearance', id=id))
            
@bp.route('/admin/backup')
@login_required
@role_required('admin')
def backup_database():
    """Create database backup"""
    backup_file = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
    
    # SQL Server backup command
    backup_query = f"""
    BACKUP DATABASE {current_app.config['SQL_DATABASE']}
    TO DISK = 'C:\\Backups\\{backup_file}'
    WITH FORMAT, MEDIANAME = 'TradeFlowBackup';
    """
    
    try:
        db.execute_command(backup_query)
        flash(f'Backup created successfully: {backup_file}', 'success')
    except Exception as e:
        flash(f'Backup failed: {str(e)}', 'danger')
    
    return redirect(url_for('main.admin_dashboard'))


@bp.route('/sales/invoices/<int:id>/add-receipt', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def add_sales_receipt(id):
    """Record a payment receipt against a sales invoice"""
    from datetime import datetime
    import random

    try:
        # Get form data
        amount = float(request.form.get('amount', 0))
        receipt_date = request.form.get('receipt_date', datetime.now().strftime('%Y-%m-%d'))
        payment_method = request.form.get('payment_method', '')
        reference_number = request.form.get('reference_number', '')
        notes = request.form.get('notes', '')

        if amount <= 0:
            flash('Payment amount must be greater than zero.', 'danger')
            return redirect(url_for('main.view_sales_invoice', id=id))

        # Fetch the invoice
        invoice = db.execute_query('SELECT * FROM sales_invoices WHERE id = ?', (id,))
        if not invoice:
            flash('Invoice not found.', 'danger')
            return redirect(url_for('main.sales_invoices'))
        invoice = invoice[0]

        total = float(invoice['total_amount'] or 0)
        paid = float(invoice['paid_amount'] or 0)
        new_paid = paid + amount

        # Prevent overpayment (allow tiny rounding)
        if new_paid > total + 0.01:
            flash(f'Payment exceeds remaining balance of ₹{(total - paid):,.2f}.', 'danger')
            return redirect(url_for('main.view_sales_invoice', id=id))

        # Determine new status
        if abs(new_paid - total) < 0.01:
            status = 'Paid'
        elif new_paid > 0:
            status = 'Partial'
        else:
            status = invoice['status']  # should not happen

        # Generate a unique receipt number
        timestamp = int(datetime.now().timestamp())
        receipt_number = f"RCP-{datetime.now().strftime('%Y%m%d')}-{timestamp % 10000:04d}"

        # Update the invoice
        db.execute_query('''
            UPDATE sales_invoices
            SET paid_amount = ?, status = ?
            WHERE id = ?
        ''', (new_paid, status, id))

        # Insert the receipt
        db.execute_query('''
            INSERT INTO payment_receipts
            (receipt_number, invoice_id, receipt_date, amount, payment_method,
             reference_number, notes, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, GETDATE())
        ''', (
            receipt_number, id, receipt_date, amount, payment_method,
            reference_number, notes, session['user_id']
        ))

        flash(f'Receipt #{receipt_number} for ₹{amount:,.2f} recorded successfully.', 'success')
        return redirect(url_for('main.view_sales_invoice', id=id))

    except Exception as e:
        print(f"Error adding receipt: {e}")
        import traceback
        traceback.print_exc()
        flash('Error recording payment.', 'danger')
        return redirect(url_for('main.view_sales_invoice', id=id))

@bp.route('/sales/invoices/delete-all', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin'])
def delete_all_sales_invoices():
    """Delete ALL sales invoices and all related records from all referencing tables"""
    import traceback
    try:
        # List of tables that reference sales_invoices, in safe deletion order
        # (no particular order needed because they don't reference each other)
        referencing_tables = [
            'debit_notes',
            'sales_invoice_items',
            'custom_clearances',
            'shipments',
            'payment_receipts',
            'credit_notes'
        ]

        for table in referencing_tables:
            try:
                db.execute_query(f'DELETE FROM {table}')
            except Exception as e:
                # If table doesn't exist or has no foreign key, just log and continue
                print(f"Note: Could not delete from {table} – {e}")

        # Finally delete all invoices
        db.execute_query('DELETE FROM sales_invoices')

        flash('All sales invoices and related records deleted successfully.', 'success')
    except Exception as e:
        print("\n❌ ERROR DELETING ALL INVOICES")
        traceback.print_exc()
        flash(f'Error deleting all invoices: {str(e)[:100]}', 'danger')

    return redirect(url_for('main.sales_invoices'))

@bp.route('/sales/invoices/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Sales'])
def delete_sales_invoice(id):
    """Delete a single sales invoice and all related records"""
    import traceback
    try:
        # Delete from all referencing tables (using WHERE clause)
        db.execute_query('DELETE FROM debit_notes WHERE invoice_id = ?', (id,))
        db.execute_query('DELETE FROM sales_invoice_items WHERE invoice_id = ?', (id,))
        db.execute_query('DELETE FROM custom_clearances WHERE related_invoice_id = ?', (id,))
        db.execute_query('DELETE FROM shipments WHERE invoice_id = ?', (id,))
        db.execute_query('DELETE FROM payment_receipts WHERE invoice_id = ?', (id,))
        db.execute_query('DELETE FROM credit_notes WHERE invoice_id = ?', (id,))

        # Finally delete the invoice
        db.execute_query('DELETE FROM sales_invoices WHERE id = ?', (id,))

        flash('Sales invoice deleted successfully.', 'success')
    except Exception as e:
        print("\n❌ ERROR DELETING INVOICE")
        traceback.print_exc()
        flash(f'Error deleting invoice: {str(e)[:100]}', 'danger')

    return redirect(url_for('main.sales_invoices'))    

@bp.route('/purchase/orders/delete/<int:id>', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin', 'Purchase'])
def delete_purchase_order(id):
    """Delete a single purchase order and all related records"""
    import traceback
    try:
        # Delete purchase order items first
        db.execute_query('DELETE FROM purchase_order_items WHERE po_id = ?', (id,))

        # Delete from other tables that might reference purchase_orders (e.g., shipments, custom_clearances)
        try:
            db.execute_query('DELETE FROM shipments WHERE po_id = ?', (id,))
        except Exception as e:
            print(f"Note: Could not delete from shipments – {e}")

        try:
            db.execute_query('DELETE FROM custom_clearances WHERE related_po_id = ?', (id,))
        except Exception as e:
            print(f"Note: Could not delete from custom_clearances – {e}")

        # Add any other dependent tables here (e.g., payment_vouchers)

        # Finally delete the purchase order
        db.execute_query('DELETE FROM purchase_orders WHERE id = ?', (id,))

        flash('Purchase order deleted successfully.', 'success')
    except Exception as e:
        print("\n❌ ERROR DELETING PURCHASE ORDER")
        traceback.print_exc()
        flash(f'Error deleting purchase order: {str(e)[:100]}', 'danger')

    return redirect(url_for('main.purchase_orders'))    

@bp.route('/purchase/orders/delete-all', methods=['POST'])
@login_required
@role_required(['Owner', 'Admin'])
def delete_all_purchase_orders():
    """Delete ALL purchase orders and related records"""
    import traceback
    try:
        # List of tables that reference purchase_orders (adjust based on your schema)
        referencing_tables = [
            'purchase_order_items',
            'shipments',           # if shipments link to po_id
            'custom_clearances',   # if clearances link to related_po_id
            # add others like payment_vouchers if they exist
        ]

        for table in referencing_tables:
            try:
                db.execute_query(f'DELETE FROM {table}')
            except Exception as e:
                print(f"Note: Could not delete from {table} – {e}")

        # Finally delete all purchase orders
        db.execute_query('DELETE FROM purchase_orders')

        flash('All purchase orders deleted successfully.', 'success')
    except Exception as e:
        print("\n❌ ERROR DELETING ALL PURCHASE ORDERS")
        traceback.print_exc()
        flash(f'Error deleting all purchase orders: {str(e)[:100]}', 'danger')

    return redirect(url_for('main.purchase_orders'))    

@bp.route('/employees/<int:id>/roles', methods=['GET', 'POST'])
@login_required
@role_required(['Owner', 'Admin'])
def manage_employee_roles(id):
    employee = db.execute_query('SELECT * FROM users WHERE id = ?', (id,))
    if not employee:
        flash('Employee not found!', 'danger')
        return redirect(url_for('main.employees'))
    employee = employee[0]

    # Get all available roles (no status column in roles table, so just ORDER BY)
    all_roles = db.execute_query('SELECT * FROM roles ORDER BY name') or []
    current_role_ids = db.execute_query('SELECT role_id FROM user_roles WHERE user_id = ?', (id,)) or []
    current_role_ids = [r['role_id'] for r in current_role_ids]

    if request.method == 'POST':
        selected_role_ids = request.form.getlist('role_ids')
        selected_role_ids = [int(r) for r in selected_role_ids if r.isdigit()]
        db.execute_query('DELETE FROM user_roles WHERE user_id = ?', (id,))
        for role_id in selected_role_ids:
            db.execute_query('INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)', (id, role_id))
        flash(f'Roles updated for {employee["name"]}', 'success')
        return redirect(url_for('main.employees'))

    return render_template('manage_roles.html',
                         employee=employee,
                         all_roles=all_roles,
                         current_role_ids=current_role_ids)