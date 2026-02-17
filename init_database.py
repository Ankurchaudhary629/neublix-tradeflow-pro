#!/usr/bin/env python3
"""
Database initialization script for ZPharma SQL Server
"""
from app import create_app, db
from app.models.user import User, Role, UserRole
from werkzeug.security import generate_password_hash
from datetime import datetime

app = create_app()

def init_database():
    """Initialize database with default data"""
    with app.app_context():
        try:
            print("Initializing ZPharma database...")
            
            # Create default roles
            roles_data = [
                ('Owner', 'System owner with full access'),
                ('Admin', 'Administrator with full access'),
                ('Accounts', 'Accounts department'),
                ('Sales', 'Sales department'),
                ('Purchase', 'Purchase department'),
                ('Marketing', 'Marketing department'),
                ('Logistics', 'Logistics department'),
                ('Customs', 'Customs documentation'),
            ]
            
            for role_name, description in roles_data:
                if not Role.query.filter_by(name=role_name).first():
                    role = Role(name=role_name, description=description)
                    db.session.add(role)
                    print(f"Created role: {role_name}")
            
            db.session.commit()
            
            # Create default admin user
            if not User.query.filter_by(username='admin@zpharma.com').first():
                admin = User(
                    employee_id='ADMIN001',
                    username='admin@zpharma.com',
                    email='admin@zpharma.com',
                    password_hash=generate_password_hash('Admin@123'),
                    full_name='System Administrator',
                    department='IT',
                    designation='Administrator',
                    date_of_joining=datetime.utcnow().date(),
                    is_active=True
                )
                db.session.add(admin)
                db.session.commit()
                
                # Assign Owner role to admin
                owner_role = Role.query.filter_by(name='Owner').first()
                if owner_role:
                    user_role = UserRole(
                        user_id=admin.id,
                        role_id=owner_role.id,
                        assigned_by=admin.id
                    )
                    db.session.add(user_role)
                    db.session.commit()
                    print(f"Created admin user: {admin.username}")
            
            print("✅ Database initialization completed!")
            
        except Exception as e:
            db.session.rollback()
            print(f"❌ Error initializing database: {e}")

if __name__ == '__main__':
    init_database()