# app/database.py - SQL Server Database Setup
import os
import sys
import secrets
import hashlib
import json
from datetime import datetime, timedelta, timezone
import pyodbc
from flask import g

class SQLServerDatabase:
    def __init__(self):
        self.SQL_SERVER = os.environ.get('SQL_SERVER', r'.\SQLEXPRESS')
        self.DATABASE = os.environ.get('SQL_DATABASE', 'TradeFlowPro')
        
    def get_connection_string(self):
        """Get SQL Server connection string"""
        return f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={self.SQL_SERVER};DATABASE={self.DATABASE};Trusted_Connection=yes;"
    
    def get_db(self):
        """Get SQL Server database connection"""
        if 'db' not in g:
            try:
                print(f"🔗 Connecting to SQL Server: {self.SQL_SERVER}")
                print(f"📁 Database: {self.DATABASE}")
                
                # Connect directly to our database
                conn_str = self.get_connection_string()
                g.db = pyodbc.connect(conn_str)
                print(f"✅ Connected to SQL Server successfully!")
                
            except pyodbc.Error as e:
                print(f"❌ SQL Server connection failed: {e}")
                print("\n💡 Common fixes:")
                print("1. Make sure SQL Server Express is running")
                print("2. Enable TCP/IP in SQL Server Configuration Manager")
                print("3. Check if database exists")
                print("   - Run in SQL Server: CREATE DATABASE TradeFlowPro")
                raise
        
        return g.db
    
    def execute_query(self, query, params=()):
        """Execute SQL query and return results"""
        cursor = self.get_db().cursor()
        
        try:
            # Debug: Print query and params
            print(f"🔍 Executing query: {query[:100]}...")
            if params:
                print(f"📋 Params: {params}")
            
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            # If SELECT query, fetch results
            if query.strip().upper().startswith('SELECT'):
                if cursor.description:
                    columns = [column[0] for column in cursor.description]
                    results = []
                    for row in cursor.fetchall():
                        results.append(dict(zip(columns, row)))
                    return results
                else:
                    return []
            else:
                # For INSERT, UPDATE, DELETE
                self.get_db().commit()
                return cursor.rowcount
                
        except pyodbc.Error as e:
            self.get_db().rollback()
            print(f"❌ Query error: {e}")
            print(f"📝 Query: {query[:200]}")
            print(f"📦 Params: {params}")
            raise e
        except Exception as e:
            self.get_db().rollback()
            print(f"❌ General error: {e}")
            raise e
        finally:
            cursor.close()
    
    def init_db(self):
        """Initialize database with proper column sizes"""
        print("\n📦 Creating/updating database tables...")
        
        tables = [
            # Users table - FR-007: Employee Master Management
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='users' AND xtype='U')
            CREATE TABLE users (
                id INT IDENTITY(1,1) PRIMARY KEY,
                employee_id NVARCHAR(50) UNIQUE NOT NULL,
                name NVARCHAR(100) NOT NULL,
                email NVARCHAR(120) UNIQUE NOT NULL,
                phone NVARCHAR(20),
                department_id INT,
                designation NVARCHAR(100),
                reporting_manager_id INT,
                date_of_joining DATE,
                status NVARCHAR(20) DEFAULT 'Active',
                password_hash NVARCHAR(255),
                last_login DATETIME,
                failed_login_attempts INT DEFAULT 0,
                account_locked_until DATETIME,
                password_changed_date DATETIME,
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Departments table
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='departments' AND xtype='U')
            CREATE TABLE departments (
                id INT IDENTITY(1,1) PRIMARY KEY,
                department_code NVARCHAR(20) UNIQUE NOT NULL,
                department_name NVARCHAR(100) NOT NULL,
                description NVARCHAR(MAX),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Roles table
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='roles' AND xtype='U')
            CREATE TABLE roles (
                id INT IDENTITY(1,1) PRIMARY KEY,
                name NVARCHAR(50) UNIQUE NOT NULL,
                description NVARCHAR(MAX),
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # User-Roles mapping
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='user_roles' AND xtype='U')
            CREATE TABLE user_roles (
                user_id INT,
                role_id INT,
                assigned_at DATETIME DEFAULT GETDATE(),
                PRIMARY KEY (user_id, role_id),
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (role_id) REFERENCES roles(id)
            )''',
            
            # Activity logs - FR-006: User Activity Logs
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='activity_logs' AND xtype='U')
            CREATE TABLE activity_logs (
                id INT IDENTITY(1,1) PRIMARY KEY,
                user_id INT,
                action NVARCHAR(200) NOT NULL,
                module NVARCHAR(50),
                details NVARCHAR(MAX),
                ip_address NVARCHAR(45),
                user_agent NVARCHAR(MAX),
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Companies table - FR-010: Company Registration
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='companies' AND xtype='U')
            CREATE TABLE companies (
                id INT IDENTITY(1,1) PRIMARY KEY,
                company_name NVARCHAR(200) NOT NULL,
                registration_number NVARCHAR(100),
                gst_number NVARCHAR(15),  -- FIXED: 15 chars for GST
                pan_number NVARCHAR(10),  -- FIXED: 10 chars for PAN
                address_line1 NVARCHAR(200),
                address_line2 NVARCHAR(200),
                city NVARCHAR(100),
                state NVARCHAR(100),
                country NVARCHAR(100) DEFAULT 'India',
                postal_code NVARCHAR(20),
                phone NVARCHAR(20),
                email NVARCHAR(120),
                bank_name NVARCHAR(100),
                account_number NVARCHAR(50),
                ifsc_code NVARCHAR(20),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Customer Types table
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='customer_types' AND xtype='U')
            CREATE TABLE customer_types (
                id INT IDENTITY(1,1) PRIMARY KEY,
                type_code NVARCHAR(20) UNIQUE NOT NULL,
                type_name NVARCHAR(100) NOT NULL,
                description NVARCHAR(MAX),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Customers table - FR-020: Customer Management
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='customers' AND xtype='U')
            CREATE TABLE customers (
                id INT IDENTITY(1,1) PRIMARY KEY,
                customer_code NVARCHAR(50) UNIQUE NOT NULL,
                customer_name NVARCHAR(200) NOT NULL,
                customer_type_id INT,
                email NVARCHAR(120),
                phone NVARCHAR(20),
                contact_person NVARCHAR(100),
                gst_number NVARCHAR(15),  -- FIXED: 15 chars for GST
                address_line1 NVARCHAR(200),
                address_line2 NVARCHAR(200),
                city NVARCHAR(100),
                state NVARCHAR(100),
                country NVARCHAR(100) DEFAULT 'India',
                postal_code NVARCHAR(20),
                payment_term_id INT,
                credit_limit DECIMAL(15, 2) DEFAULT 0,
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE(),
                FOREIGN KEY (customer_type_id) REFERENCES customer_types(id)
            )''',
            
            # Supplier Types table
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='supplier_types' AND xtype='U')
            CREATE TABLE supplier_types (
                id INT IDENTITY(1,1) PRIMARY KEY,
                type_code NVARCHAR(20) UNIQUE NOT NULL,
                type_name NVARCHAR(100) NOT NULL,
                description NVARCHAR(MAX),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )''',
            
            # Suppliers table - FR-030: Supplier Management
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='suppliers' AND xtype='U')
            CREATE TABLE suppliers (
                id INT IDENTITY(1,1) PRIMARY KEY,
                supplier_code NVARCHAR(50) UNIQUE NOT NULL,
                supplier_name NVARCHAR(200) NOT NULL,
                supplier_type_id INT,
                email NVARCHAR(120),
                phone NVARCHAR(20),
                gst_number NVARCHAR(15),  -- FIXED: 15 chars for GST
                pan_number NVARCHAR(10),  -- FIXED: 10 chars for PAN
                address_line1 NVARCHAR(200),
                address_line2 NVARCHAR(200),
                city NVARCHAR(100),
                state NVARCHAR(100),
                country NVARCHAR(100) DEFAULT 'India',
                postal_code NVARCHAR(20),
                bank_name NVARCHAR(100),
                account_number NVARCHAR(50),
                ifsc_code NVARCHAR(20),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE(),
                FOREIGN KEY (supplier_type_id) REFERENCES supplier_types(id)
            )''',
            
            # Payment Terms table
            '''IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='payment_terms' AND xtype='U')
            CREATE TABLE payment_terms (
                id INT IDENTITY(1,1) PRIMARY KEY,
                term_code NVARCHAR(20) UNIQUE NOT NULL,
                term_name NVARCHAR(100) NOT NULL,
                days INT DEFAULT 0,
                description NVARCHAR(MAX),
                status NVARCHAR(20) DEFAULT 'Active',
                created_by INT,
                created_at DATETIME DEFAULT GETDATE()
            )'''
        ]
        
        for table_sql in tables:
            try:
                self.execute_query(table_sql)
                # Extract table name for logging
                if "CREATE TABLE" in table_sql:
                    table_name = table_sql.split("'")[1]  # Get table name from quotes
                    print(f"✅ Created/verified {table_name} table")
            except Exception as e:
                if "There is already an object named" in str(e):
                    pass  # Table already exists
                else:
                    print(f"⚠️  Error with {table_sql[:50]}...: {str(e)[:100]}")
        
        # Create default data
        self.create_default_data()
    
    def create_default_data(self):
        """Create default admin user and reference data"""
        print("\n👤 Creating default data...")
        
        try:
            # Create default roles
            default_roles = [
                ('Owner', 'System owner with full access'),
                ('Admin', 'Administrator with management rights'),
                ('Sales', 'Sales department user'),
                ('Purchase', 'Purchase department user'),
                ('Accounts', 'Accounts department user'),
                ('Marketing', 'Marketing department user'),
                ('Logistics', 'Logistics department user'),
                ('Customs', 'Customs clearance department user'),
            ]
            
            for role_name, description in default_roles:
                existing = self.execute_query("SELECT id FROM roles WHERE name = ?", (role_name,))
                if not existing:
                    self.execute_query(
                        "INSERT INTO roles (name, description) VALUES (?, ?)",
                        (role_name, description)
                    )
            
            print("✅ Default roles created")
            
            # Create default departments
            default_departments = [
                ('ADMIN', 'Administration'),
                ('SALES', 'Sales'),
                ('PURCH', 'Purchase'),
                ('ACCNT', 'Accounts'),
                ('MRKT', 'Marketing'),
                ('LOGIS', 'Logistics'),
                ('CUST', 'Customs'),
                ('HR', 'Human Resources'),
            ]
            
            for dept_code, dept_name in default_departments:
                existing = self.execute_query("SELECT id FROM departments WHERE department_code = ?", (dept_code,))
                if not existing:
                    self.execute_query(
                        "INSERT INTO departments (department_code, department_name) VALUES (?, ?)",
                        (dept_code, dept_name)
                    )
            
            print("✅ Default departments created")
            
            # Create default customer types
            customer_types = [
                ('LOCAL', 'Local Customer'),
                ('INTERNATIONAL', 'International Customer'),
                ('GOVT', 'Government Customer'),
                ('DEALER', 'Dealer'),
                ('RETAIL', 'Retail Customer'),
            ]
            
            for type_code, type_name in customer_types:
                existing = self.execute_query("SELECT id FROM customer_types WHERE type_code = ?", (type_code,))
                if not existing:
                    self.execute_query(
                        "INSERT INTO customer_types (type_code, type_name) VALUES (?, ?)",
                        (type_code, type_name)
                    )
            
            print("✅ Default customer types created")
            
            # Create default supplier types
            supplier_types = [
                ('DOMESTIC', 'Domestic Supplier'),
                ('INTERNATIONAL', 'International Supplier'),
                ('MANUFACTURER', 'Manufacturer'),
                ('DISTRIBUTOR', 'Distributor'),
                ('WHOLESALER', 'Wholesaler'),
            ]
            
            for type_code, type_name in supplier_types:
                existing = self.execute_query("SELECT id FROM supplier_types WHERE type_code = ?", (type_code,))
                if not existing:
                    self.execute_query(
                        "INSERT INTO supplier_types (type_code, type_name) VALUES (?, ?)",
                        (type_code, type_name)
                    )
            
            print("✅ Default supplier types created")
            
            # Create default payment terms
            payment_terms = [
                ('ADVANCE', 'Advance Payment', 0),
                ('CASH', 'Cash on Delivery', 0),
                ('NET7', 'Net 7 Days', 7),
                ('NET15', 'Net 15 Days', 15),
                ('NET30', 'Net 30 Days', 30),
                ('NET60', 'Net 60 Days', 60),
            ]
            
            for term_code, term_name, days in payment_terms:
                existing = self.execute_query("SELECT id FROM payment_terms WHERE term_code = ?", (term_code,))
                if not existing:
                    self.execute_query(
                        "INSERT INTO payment_terms (term_code, term_name, days) VALUES (?, ?, ?)",
                        (term_code, term_name, days)
                    )
            
            print("✅ Default payment terms created")
            
            # Create default admin user
            existing_admin = self.execute_query("SELECT id FROM users WHERE email = ?", ('admin@tradeflow.com',))
            if not existing_admin:
                # Hash password
                password_hash = self.hash_password('Admin@123')
                
                self.execute_query('''
                    INSERT INTO users (
                        employee_id, name, email, department_id, 
                        designation, status, password_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', ('ADMIN001', 'System Administrator', 'admin@tradeflow.com', 
                      1, 'System Admin', 'Active', password_hash))
                
                # Get admin ID and assign Owner role
                admin_result = self.execute_query("SELECT id FROM users WHERE email = ?", ('admin@tradeflow.com',))
                if admin_result:
                    admin_id = admin_result[0]['id']
                    owner_role = self.execute_query("SELECT id FROM roles WHERE name = ?", ('Owner',))
                    if owner_role:
                        self.execute_query(
                            "INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)",
                            (admin_id, owner_role[0]['id'])
                        )
                
                print("✅ Default admin user created")
                print("   📧 Email: admin@tradeflow.com")
                print("   🔐 Password: Admin@123")
                
        except Exception as e:
            print(f"⚠️  Error creating default data: {e}")
    
    @staticmethod
    def hash_password(password):
      """Hash a password for storing"""
      salt = secrets.token_hex(16)  # 16 bytes = 32 hex chars
      password_hash = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100000
    )
      return f"{salt}${password_hash.hex()}"

    # Generate hash for 'Admin@123'
    password_hash = hash_password('Admin@123')
    print(f"Password hash: {password_hash}")
    
    @staticmethod
    def verify_password(stored_password, provided_password):
      """Verify a stored password against one provided by user"""
      if not stored_password:
        return False
    
       # Check if it's new format (PBKDF2 with $ separator)
      if '$' in stored_password:
        try:
            salt, stored_hash = stored_password.split('$', 1)
            password_hash = hashlib.pbkdf2_hmac(
                'sha256',
                provided_password.encode('utf-8'),
                salt.encode('utf-8'),
                100000
            )
            return password_hash.hex() == stored_hash
        except:
          return False
      else:
        # Old format: MD5 first 10 chars
        # Check if it's a 10-character hex string
        if len(stored_password) == 10 and all(c in '0123456789abcdef' for c in stored_password.lower()):
            # Calculate MD5 and compare first 10 chars
            md5_hash = hashlib.md5(provided_password.encode('utf-8')).hexdigest()
            return md5_hash[:10] == stored_password.lower()
    
      return False
# Create global database instance
db = SQLServerDatabase()