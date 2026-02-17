# run.py
import sys
import os
import warnings

# Suppress all warnings
warnings.filterwarnings("ignore")

# Environment variables
os.environ['FLASK_ENV'] = os.environ.get('FLASK_ENV', 'development')
os.environ['FLASK_DEBUG'] = os.environ.get('FLASK_DEBUG', '1')

print("🚀 Starting NeuBlix TradeFlow Pro...")
print("=" * 70)
print("📁 Working directory:", os.getcwd())

try:
    # Import and create app
    from app import create_app
    
    app = create_app()
    
    # Debug info
    print("✅ Flask app created successfully")
    print(f"🌐 Server: http://127.0.0.1:5000")
    print(f"🔧 Debug mode: ON")
    print("=" * 70)
    
    # Check if templates exist
    templates_dir = os.path.join('app', 'templates')
    if os.path.exists(templates_dir):
        print(f"✅ Templates directory: {templates_dir}")
        templates = os.listdir(templates_dir)
        print(f"📄 Templates found: {len(templates)} files")
    else:
        print(f"⚠️  Templates directory not found: {templates_dir}")
        print("Creating templates directory...")
        os.makedirs(templates_dir, exist_ok=True)
    
    # Check for required templates
    required_templates = ['login.html', 'dashboard.html']
    missing = []
    for template in required_templates:
        if not os.path.exists(os.path.join(templates_dir, template)):
            missing.append(template)
    
    if missing:
        print(f"⚠️  Missing templates: {', '.join(missing)}")
        print("Creating basic templates...")
        # Create basic login.html if missing (no hard-coded credentials)
        if 'login.html' in missing:
            with open(os.path.join(templates_dir, 'login.html'), 'w') as f:
                f.write("""<!DOCTYPE html>
<html>
<head>
    <title>TradeFlow Pro - Login</title>
    <style>
        body { font-family: Arial; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); height: 100vh; display: flex; align-items: center; justify-content: center; margin: 0; }
        .login-container { background: white; padding: 40px; border-radius: 10px; box-shadow: 0 10px 40px rgba(0,0,0,0.1); width: 100%; max-width: 400px; }
        .logo { text-align: center; margin-bottom: 30px; color: #333; }
        .form-group { margin-bottom: 20px; }
        input { width: 100%; padding: 12px; border: 1px solid #ddd; border-radius: 5px; font-size: 16px; box-sizing: border-box; }
        button { width: 100%; padding: 14px; background: #667eea; color: white; border: none; border-radius: 5px; font-size: 16px; cursor: pointer; }
    </style>
</head>
<body>
    <div class="login-container">
        <div class="logo">
            <h1>TradeFlow Pro</h1>
            <p>Enterprise Trading Platform</p>
        </div>
        <form method="POST" action="/login">
            <div class="form-group">
                <input type="email" name="email" placeholder="Email" required>
            </div>
            <div class="form-group">
                <input type="password" name="password" placeholder="Password" required>
            </div>
            <button type="submit">Login</button>
        </form>
    </div>
</body>
</html>""")
                print("✅ Created basic login.html")
    
    print("\n📢 Application is ready!")
    print("=" * 70)
    
    # Run the app
    if __name__ == '__main__':
        app.run(debug=True, host='0.0.0.0', port=5000)

except Exception as e:
    print(f"❌ Error starting app: {str(e)}")
    print(f"🔍 Python version: {sys.version}")
    print("💡 Try: pip install -r requirements.txt")
    sys.exit(1)

  