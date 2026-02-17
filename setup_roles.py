# setup_roles.py
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import db

def setup_default_roles():
    """Setup default roles if they don't exist"""
    print("Setting up default roles...")
    
    default_roles = [
        ('Owner', 'System owner with full access'),
        ('Admin', 'Administrator with management rights'),
        ('Sales', 'Sales department user'),
        ('Purchase', 'Purchase department user'),
        ('Accounts', 'Accounts department user'),
        ('Marketing', 'Marketing department user'),
        ('Logistics', 'Logistics department user'),
        ('Customs', 'Customs clearance department user')
    ]
    
    for role_name, description in default_roles:
        # Check if role exists
        existing = db.execute_query('SELECT id FROM roles WHERE name = ?', (role_name,))
        
        if not existing:
            # Insert role
            db.execute_query('INSERT INTO roles (name, description) VALUES (?, ?)', 
                           (role_name, description))
            print(f"Created role: {role_name}")
        else:
            print(f"Role already exists: {role_name}")
    
    print("\nDefault roles setup complete!")

if __name__ == "__main__":
    setup_default_roles()