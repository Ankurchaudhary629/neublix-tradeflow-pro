# app/routes/products.py - MINIMAL PLACEHOLDER
from flask import Blueprint, render_template

products_bp = Blueprint('products', __name__, url_prefix='/products')

@products_bp.route('/')
def products():
    return "Products module - Coming Soon"

@products_bp.route('/create')
def create_product():
    return "Create Product - Coming Soon"