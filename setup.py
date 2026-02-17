#!/usr/bin/env python3
"""
Setup script for NeuBlix TradeFlow Pro
"""
import os
import sys
import subprocess
from pathlib import Path

def run_command(command, description):
    """Run a shell command"""
    print(f"\n🔧 {description}...")
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ {description}")
            return True
        else:
            print(f"❌ Error: {result.stderr[:200]}")
            return False
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return False

def create_directories():
    """Create necessary directories"""
    print("\n📁 Creating project structure...")
    
    directories = [
        'app/models',
        'app/controllers',
        'app/views/templates/auth',
        'app/views/templates/customer',
        'app/views/templates/sales',
        'uploads',
        'instance'
    ]
    
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
        print(f"   Created: {directory}/")
    
    return True

def create_init_files():
    """Create __init__.py files"""
    print("\n📝 Creating initialization files...")
    
    init_files = [
        'app/__init__.py',
        'app/models/__init__.py',
        'app/controllers/__init__.py'
    ]
    
    for init_file in init_files:
        Path(init_file).touch()
        print(f"   Created: {init_file}")
    
    return True

def install_dependencies():
    """Install required packages"""
    print("\n📦 Installing dependencies...")
    
    packages = [
        "flask>=2.3.0",
        "werkzeug>=2.3.0",
        "pyodbc>=4.0.0",
        "python-dotenv>=1.0.0",
    ]
    
    all_success = True
    for package in packages:
        success = run_command(f"pip install {package}", f"Installing {package}")
        all_success = all_success and success
    
    return all_success

def test_setup():
    """Test if setup was successful (Flask only; DB is SQL Server via app/database.py)"""
    print("\n🧪 Testing setup...")
    try:
        import flask
        print("✅ Flask installed:", flask.__version__)
        return True
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False

def main():
    print("🚀 Setting up NeuBlix TradeFlow Pro")
    print("=" * 70)
    
    # Check Python version
    print(f"🐍 Python version: {sys.version}")
    
    # Create directories
    create_directories()
    create_init_files()
    
    # Install dependencies
    install_dependencies()
    
    # Test setup
    if test_setup():
        print("\n" + "=" * 70)
        print("🎉 Setup completed successfully!")
        print("\n📋 Next steps:")
        print("1. Copy the provided code files to their respective directories")
        print("2. Run: python run.py")
        print("3. Open: http://localhost:5000")
        print("4. Set SECRET_KEY and DB settings in .env, then run: python run.py")
        print("\n📁 Project structure created:")
        print("   app/")
        print("   ├── __init__.py")
        print("   ├── models/")
        print("   ├── controllers/")
        print("   ├── views/templates/")
        print("   └── routes.py")
        print("=" * 70)
    else:
        print("\n❌ Setup failed. Please check the errors above.")

if __name__ == "__main__":
    main()