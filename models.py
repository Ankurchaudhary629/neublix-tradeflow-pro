# models.py
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()

# Association table for many-to-many relationship between Users and Roles
user_roles = db.Table('user_roles',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    db.Column('role_id', db.Integer, db.ForeignKey('role.id'), primary_key=True),
    db.Column('assigned_by', db.Integer, db.ForeignKey('user.id')),
    db.Column('assigned_date', db.DateTime, default=datetime.utcnow)
)

# FR-007: Employee Master Management
class User(db.Model):
    __tablename__ = 'user'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    department = db.Column(db.String(100))
    designation = db.Column(db.String(100))
    reporting_manager_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date_of_joining = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='Active')  # Active/Inactive
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Authentication fields
    password_hash = db.Column(db.String(256))
    last_login = db.Column(db.DateTime)
    failed_login_attempts = db.Column(db.Integer, default=0)
    account_locked_until = db.Column(db.DateTime)
    password_changed_date = db.Column(db.DateTime)
    
    # Relationships
    roles = db.relationship('Role', secondary=user_roles,
                           backref=db.backref('users', lazy='dynamic'))
    activity_logs = db.relationship('ActivityLog', backref='user', lazy=True)
    reporting_manager = db.relationship('User', remote_side=[id], backref='subordinates')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        self.password_changed_date = datetime.utcnow()
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def has_role(self, role_name):
        return any(role.name == role_name for role in self.roles)
    
    def has_permission(self, permission_name):
        for role in self.roles:
            if any(permission.name == permission_name for permission in role.permissions):
                return True
        return False

# Role Management
class Role(db.Model):
    __tablename__ = 'role'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    permissions = db.relationship('Permission', secondary='role_permissions',
                                 backref=db.backref('roles', lazy='dynamic'))

# Permission Management
class Permission(db.Model):
    __tablename__ = 'permission'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    module = db.Column(db.String(50))
    description = db.Column(db.Text)

# Association table for Roles and Permissions
role_permissions = db.Table('role_permissions',
    db.Column('role_id', db.Integer, db.ForeignKey('role.id'), primary_key=True),
    db.Column('permission_id', db.Integer, db.ForeignKey('permission.id'), primary_key=True)
)

# FR-006: User Activity Logs
class ActivityLog(db.Model):
    __tablename__ = 'activity_log'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(100), nullable=False)
    module = db.Column(db.String(50))
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    @property
    def details_json(self):
        return json.loads(self.details) if self.details else {}

# FR-010: Company Registration Module
class Company(db.Model):
    __tablename__ = 'company'
    
    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(200), nullable=False)
    registration_number = db.Column(db.String(100))
    gst_number = db.Column(db.String(15))
    pan_number = db.Column(db.String(10))
    iec_code = db.Column(db.String(10))
    
    # Address
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    country = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    
    # Contact
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    website = db.Column(db.String(200))
    
    # Banking
    bank_name = db.Column(db.String(100))
    account_number = db.Column(db.String(50))
    ifsc_code = db.Column(db.String(20))
    branch = db.Column(db.String(100))
    
    # Additional
    logo_url = db.Column(db.String(500))
    status = db.Column(db.String(20), default='Active')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

class CompanyBranch(db.Model):
    __tablename__ = 'company_branch'
    
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    branch_name = db.Column(db.String(200), nullable=False)
    branch_code = db.Column(db.String(50))
    
    # Address
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    country = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    
    # Contact
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    
    # Banking (if different)
    bank_name = db.Column(db.String(100))
    account_number = db.Column(db.String(50))
    ifsc_code = db.Column(db.String(20))
    
    status = db.Column(db.String(20), default='Active')
    
    # Relationships
    company = db.relationship('Company', backref=db.backref('branches', lazy=True))

# FR-020: Customer Management Module
class Customer(db.Model):
    __tablename__ = 'customer'
    
    id = db.Column(db.Integer, primary_key=True)
    customer_code = db.Column(db.String(50), unique=True, nullable=False)
    customer_name = db.Column(db.String(200), nullable=False)
    customer_type = db.Column(db.String(20), nullable=False)  # Local or International
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    
    # Contact Person
    contact_person = db.Column(db.String(100))
    contact_email = db.Column(db.String(120))
    contact_phone = db.Column(db.String(20))
    
    # Tax Information
    gst_number = db.Column(db.String(15))
    pan_number = db.Column(db.String(10))
    tax_id = db.Column(db.String(50))  # For international
    
    # Address
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    country = db.Column(db.String(100), default='India')
    postal_code = db.Column(db.String(20))
    
    # Payment
    payment_terms = db.Column(db.String(100))
    credit_limit = db.Column(db.Numeric(15, 2), default=0)
    currency = db.Column(db.String(10), default='INR')
    
    # Additional
    customer_category = db.Column(db.String(50))
    pricing_tier = db.Column(db.String(50))
    outstanding_balance = db.Column(db.Numeric(15, 2), default=0)
    
    status = db.Column(db.String(20), default='Active')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    invoices = db.relationship('SalesInvoice', backref='customer', lazy=True)

# FR-030: Supplier Management Module
class Supplier(db.Model):
    __tablename__ = 'supplier'
    
    id = db.Column(db.Integer, primary_key=True)
    supplier_code = db.Column(db.String(50), unique=True, nullable=False)
    supplier_name = db.Column(db.String(200), nullable=False)
    supplier_type = db.Column(db.String(20), nullable=False)  # Domestic or International
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    website = db.Column(db.String(200))
    
    # Tax Information
    gst_number = db.Column(db.String(15))
    pan_number = db.Column(db.String(10))
    tax_id = db.Column(db.String(50))
    
    # Address
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    country = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    
    # Banking
    bank_name = db.Column(db.String(100))
    account_number = db.Column(db.String(50))
    ifsc_code = db.Column(db.String(20))
    swift_code = db.Column(db.String(20))
    iban = db.Column(db.String(50))
    branch = db.Column(db.String(100))
    
    # Payment
    payment_terms = db.Column(db.String(100))
    currency = db.Column(db.String(10), default='INR')
    preferred_payment_method = db.Column(db.String(50))
    
    # International Trade
    incoterms = db.Column(db.String(10))  # FOB, CIF, CFR, EXW, DDP, DDU
    port_of_loading = db.Column(db.String(100))
    shipping_preferences = db.Column(db.Text)
    
    # Additional
    product_category = db.Column(db.String(100))
    lead_time_days = db.Column(db.Integer)
    supplier_rating = db.Column(db.Numeric(3, 2))
    performance_notes = db.Column(db.Text)
    
    status = db.Column(db.String(20), default='Active')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    purchase_orders = db.relationship('PurchaseOrder', backref='supplier', lazy=True)

# FR-040: Purchase Order Module
class PurchaseOrder(db.Model):
    __tablename__ = 'purchase_order'
    
    id = db.Column(db.Integer, primary_key=True)
    po_number = db.Column(db.String(50), unique=True, nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'), nullable=False)
    po_date = db.Column(db.DateTime, nullable=False)
    expected_delivery_date = db.Column(db.DateTime)
    
    # Payment
    payment_terms = db.Column(db.String(100))
    currency = db.Column(db.String(10), default='INR')
    
    # Totals
    subtotal = db.Column(db.Numeric(15, 2), default=0)
    tax_amount = db.Column(db.Numeric(15, 2), default=0)
    total_amount = db.Column(db.Numeric(15, 2), default=0)
    
    # Status
    status = db.Column(db.String(50), default='Draft')  # Draft, Sent, Acknowledged, Partially Received, Completed, Cancelled
    approval_status = db.Column(db.String(50))
    
    # Metadata
    notes = db.Column(db.Text)
    sent_date = db.Column(db.DateTime)
    acknowledged_date = db.Column(db.DateTime)
    completed_date = db.Column(db.DateTime)
    
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    items = db.relationship('PurchaseOrderItem', backref='purchase_order', lazy=True, cascade='all, delete-orphan')

class PurchaseOrderItem(db.Model):
    __tablename__ = 'purchase_order_item'
    
    id = db.Column(db.Integer, primary_key=True)
    po_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'), nullable=False)
    item_code = db.Column(db.String(100))
    description = db.Column(db.Text, nullable=False)
    quantity = db.Column(db.Numeric(12, 3), nullable=False)
    unit = db.Column(db.String(20))
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    
    # Tax
    cgst_percent = db.Column(db.Numeric(5, 2), default=0)
    sgst_percent = db.Column(db.Numeric(5, 2), default=0)
    igst_percent = db.Column(db.Numeric(5, 2), default=0)
    tax_amount = db.Column(db.Numeric(12, 2), default=0)
    
    # Received
    received_quantity = db.Column(db.Numeric(12, 3), default=0)
    
    # Metadata
    hsn_code = db.Column(db.String(10))
    
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

# FR-050: Sales Invoice Module
class SalesInvoice(db.Model):
    __tablename__ = 'sales_invoice'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    invoice_date = db.Column(db.DateTime, nullable=False)
    due_date = db.Column(db.DateTime)
    invoice_type = db.Column(db.String(20))  # Local, Export, SEZ
    po_reference = db.Column(db.String(100))
    
    # Shipping
    transport_mode = db.Column(db.String(50))  # Air, Sea, Road
    port_of_loading = db.Column(db.String(100))
    port_of_discharge = db.Column(db.String(100))
    shipping_terms = db.Column(db.String(10))  # FOB, CIF, CFR, EXW
    lr_awb_number = db.Column(db.String(100))
    freight_charges = db.Column(db.Numeric(15, 2), default=0)
    
    # Payment
    payment_terms = db.Column(db.String(100))
    currency = db.Column(db.String(10), default='INR')
    
    # Totals
    subtotal = db.Column(db.Numeric(15, 2), default=0)
    tax_amount = db.Column(db.Numeric(15, 2), default=0)
    total_amount = db.Column(db.Numeric(15, 2), default=0)
    amount_paid = db.Column(db.Numeric(15, 2), default=0)
    balance_due = db.Column(db.Numeric(15, 2), default=0)
    
    # Status
    status = db.Column(db.String(50), default='Draft')  # Draft, Sent, Paid, Partially Paid, Overdue, Cancelled
    sent_date = db.Column(db.DateTime)
    paid_date = db.Column(db.DateTime)
    
    # Metadata
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    items = db.relationship('SalesInvoiceItem', backref='sales_invoice', lazy=True, cascade='all, delete-orphan')
    payments = db.relationship('PaymentReceipt', backref='sales_invoice', lazy=True)

class SalesInvoiceItem(db.Model):
    __tablename__ = 'sales_invoice_item'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('sales_invoice.id'), nullable=False)
    hsn_sac_code = db.Column(db.String(10))
    description = db.Column(db.Text, nullable=False)
    quantity = db.Column(db.Numeric(12, 3), nullable=False)
    unit = db.Column(db.String(20))
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    
    # Tax
    cgst_percent = db.Column(db.Numeric(5, 2), default=0)
    sgst_percent = db.Column(db.Numeric(5, 2), default=0)
    igst_percent = db.Column(db.Numeric(5, 2), default=0)
    tax_amount = db.Column(db.Numeric(12, 2), default=0)
    
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

# FR-060: Custom Clearance Module
class CustomClearance(db.Model):
    __tablename__ = 'custom_clearance'
    
    id = db.Column(db.Integer, primary_key=True)
    clearance_type = db.Column(db.String(20), nullable=False)  # Import, Export
    shipping_bill_number = db.Column(db.String(100))
    bill_of_entry = db.Column(db.String(100))
    bill_of_lading = db.Column(db.String(100))
    port_of_loading = db.Column(db.String(100))
    port_of_discharge = db.Column(db.String(100))
    custom_duty = db.Column(db.Numeric(15, 2), default=0)
    
    # Agent
    custom_agent = db.Column(db.String(200))
    agent_contact = db.Column(db.String(100))
    
    # Dates
    filed_date = db.Column(db.DateTime)
    clearance_date = db.Column(db.DateTime)
    expected_clearance_date = db.Column(db.DateTime)
    
    # Status
    status = db.Column(db.String(50), default='Pending')
    clearance_status = db.Column(db.Text)
    
    # Documents
    documents_checklist = db.Column(db.Text)  # JSON list of documents
    
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    related_invoice_id = db.Column(db.Integer, db.ForeignKey('sales_invoice.id'))
    related_po_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'))

# FR-070: Logistics Management Module
class Shipment(db.Model):
    __tablename__ = 'shipment'
    
    id = db.Column(db.Integer, primary_key=True)
    shipment_number = db.Column(db.String(50), unique=True, nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey('sales_invoice.id'))
    po_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'))
    
    # Transport
    transport_mode = db.Column(db.String(50), nullable=False)  # Air, Sea, Road
    carrier_name = db.Column(db.String(200))
    shipping_line = db.Column(db.String(200))
    
    # Details
    container_number = db.Column(db.String(100))
    container_size = db.Column(db.String(20))
    flight_number = db.Column(db.String(50))
    vehicle_number = db.Column(db.String(50))
    
    # Tracking
    tracking_number = db.Column(db.String(100))
    awb_bl_number = db.Column(db.String(100))
    
    # Dates
    shipment_date = db.Column(db.DateTime)
    expected_delivery_date = db.Column(db.DateTime)
    actual_delivery_date = db.Column(db.DateTime)
    
    # Costs
    freight_cost = db.Column(db.Numeric(15, 2), default=0)
    insurance_cost = db.Column(db.Numeric(15, 2), default=0)
    other_charges = db.Column(db.Numeric(15, 2), default=0)
    total_cost = db.Column(db.Numeric(15, 2), default=0)
    
    # Status
    status = db.Column(db.String(50), default='Created')
    tracking_updates = db.Column(db.Text)  # JSON array of updates
    
    # POD
    pod_received = db.Column(db.Boolean, default=False)
    pod_url = db.Column(db.String(500))
    pod_received_date = db.Column(db.DateTime)
    
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

# Payment Receipts
class PaymentReceipt(db.Model):
    __tablename__ = 'payment_receipt'
    
    id = db.Column(db.Integer, primary_key=True)
    receipt_number = db.Column(db.String(50), unique=True, nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey('sales_invoice.id'))
    receipt_date = db.Column(db.DateTime, nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    payment_method = db.Column(db.String(50))
    reference_number = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

# Credit/Debit Notes
class CreditNote(db.Model):
    __tablename__ = 'credit_note'
    
    id = db.Column(db.Integer, primary_key=True)
    note_number = db.Column(db.String(50), unique=True, nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey('sales_invoice.id'))
    note_date = db.Column(db.DateTime, nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    reason = db.Column(db.Text)
    status = db.Column(db.String(20), default='Active')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)