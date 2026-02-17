# decorators.py - FINAL CORRECT VERSION
from functools import wraps
from flask import flash, redirect, url_for, session

def login_required(f):
    """Decorator to require login (using sessions)"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('main.login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(required_role):
    """
    Decorator to require specific role(s) for a route
    
    Usage:
    @role_required('admin')  # Single role
    @role_required(['admin', 'manager'])  # Multiple roles
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Check if user is logged in (using session)
            if 'user_id' not in session:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('main.login'))
            
            # Convert to list if string
            roles = [required_role] if isinstance(required_role, str) else required_role
            
            # Get user roles from session
            user_roles = session.get('user_roles', [])
            
            # Check if user has any of the required roles
            has_role = any(role in user_roles for role in roles)
            
            if not has_role:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('main.dashboard'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Aliases for backward compatibility
def admin_required(f):
    return role_required('admin')(f)

def manager_required(f):
    return role_required('manager')(f)

def any_role_required(*roles):
    return role_required(list(roles))