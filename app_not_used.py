from flask import Flask, request, jsonify, session, redirect, url_for
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime, timedelta
import secrets

app = Flask(__name__)

app.secret_key = secrets.token_hex(32)  # Generate secure secret key
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

CORS(app, supports_credentials=True)

DATABASE = 'optiplus.db'

# ==================== DATABASE INITIALIZATION ====================

def init_db():
    """Initialize SQLite database with users table"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            age INTEGER,
            has_eye_issues BOOLEAN DEFAULT 0,
            left_eye TEXT,
            right_eye TEXT,
            eye_condition TEXT,
            profile_image TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully!")

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

# ==================== HELPER FUNCTIONS ====================

def get_user_by_username(username):
    """Fetch user by username"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
    user = cursor.fetchone()
    conn.close()
    return user

def user_to_dict(user_row):
    """Convert database row to dictionary"""
    if not user_row:
        return None
    
    return {
        'id': user_row['id'],
        'username': user_row['username'],
        'fullName': user_row['full_name'],
        'email': user_row['email'],
        'phone': user_row['phone'],
        'age': user_row['age'],
        'hasEyeIssues': bool(user_row['has_eye_issues']),
        'eyesight': {
            'leftEye': user_row['left_eye'],
            'rightEye': user_row['right_eye'],
            'condition': user_row['eye_condition']
        } if user_row['has_eye_issues'] else None,
        'profileImage': user_row['profile_image'],
        'createdAt': user_row['created_at'],
        'lastUpdated': user_row['last_updated']
    }

# ==================== ROUTES ====================

@app.route('/api/check-username', methods=['POST'])
def check_username():
    """Check if username already exists"""
    data = request.json
    username = data.get('username', '').strip()
    
    if not username:
        return jsonify({'exists': False})
    
    user = get_user_by_username(username)
    return jsonify({'exists': user is not None})

@app.route('/api/register', methods=['POST'])
def register():
    """Register new user with full details"""
    data = request.json
    
    # Validate required fields
    required_fields = ['username', 'password', 'fullName', 'email', 'phone', 'age']
    for field in required_fields:
        if not data.get(field):
            return jsonify({'success': False, 'message': f'{field} is required'}), 400
    
    username = data['username'].strip().lower()
    password = data['password']
    
    # Validate username length
    if len(username) < 3:
        return jsonify({'success': False, 'message': 'Username must be at least 3 characters'}), 400
    
    # Validate password length
    if len(password) < 6:
        return jsonify({'success': False, 'message': 'Password must be at least 6 characters'}), 400
    
    # Check if username already exists
    if get_user_by_username(username):
        return jsonify({'success': False, 'message': 'Username already exists'}), 400
    
    # Hash password
    password_hash = generate_password_hash(password)
    
    # Insert user into database
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO users (
                username, password_hash, full_name, email, phone, age,
                has_eye_issues, left_eye, right_eye, eye_condition, profile_image
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            username,
            password_hash,
            data['fullName'],
            data['email'],
            data['phone'],
            data['age'],
            1 if data.get('hasEyeIssues') else 0,
            data.get('leftEye', ''),
            data.get('rightEye', ''),
            data.get('eyeCondition', ''),
            data.get('profileImage', '')
        ))
        
        conn.commit()
        user_id = cursor.lastrowid
        conn.close()
        
        # Create session
        session.permanent = True
        session['user_id'] = user_id
        session['username'] = username
        
        return jsonify({
            'success': True,
            'message': 'Registration successful!',
            'user': {
                'id': user_id,
                'username': username,
                'fullName': data['fullName']
            }
        })
        
    except Exception as e:
        print(f"Registration error: {str(e)}")
        return jsonify({'success': False, 'message': 'Registration failed'}), 500

@app.route('/api/login', methods=['POST'])
def login():
    """Login existing user with username and password"""
    data = request.json
    
    username = data.get('username', '').strip().lower()
    password = data.get('password', '')
    
    if not username or not password:
        return jsonify({'success': False, 'message': 'Username and password required'}), 400
    
    # Get user from database
    user = get_user_by_username(username)
    
    if not user:
        return jsonify({'success': False, 'message': 'Invalid username or password'}), 401
    
    # Verify password
    if not check_password_hash(user['password_hash'], password):
        return jsonify({'success': False, 'message': 'Invalid username or password'}), 401
    
    # Create session
    session.permanent = True
    session['user_id'] = user['id']
    session['username'] = user['username']
    
    return jsonify({
        'success': True,
        'message': 'Login successful!',
        'user': user_to_dict(user)
    })

@app.route('/api/profile', methods=['GET'])
def get_profile():
    """Get current user's profile"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not authenticated'}), 401
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return jsonify({'success': False, 'message': 'User not found'}), 404
    
    return jsonify({
        'success': True,
        'user': user_to_dict(user)
    })

@app.route('/api/profile', methods=['PUT'])
def update_profile():
    """Update user profile"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not authenticated'}), 401
    
    data = request.json
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE users SET
                full_name = ?,
                email = ?,
                phone = ?,
                age = ?,
                has_eye_issues = ?,
                left_eye = ?,
                right_eye = ?,
                eye_condition = ?,
                profile_image = ?,
                last_updated = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data.get('fullName', ''),
            data.get('email', ''),
            data.get('phone', ''),
            data.get('age', 0),
            1 if data.get('hasEyeIssues') else 0,
            data.get('leftEye', ''),
            data.get('rightEye', ''),
            data.get('eyeCondition', ''),
            data.get('profileImage', ''),
            session['user_id']
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Profile updated successfully!'
        })
        
    except Exception as e:
        print(f"Update error: {str(e)}")
        return jsonify({'success': False, 'message': 'Update failed'}), 500

@app.route('/api/logout', methods=['POST'])
def logout():
    """Logout user"""
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully'})

@app.route('/api/session', methods=['GET'])
def check_session():
    """Check if user is logged in"""
    if 'user_id' in session:
        return jsonify({
            'authenticated': True,
            'username': session.get('username')
        })
    return jsonify({'authenticated': False})

# ==================== MAIN ====================



if __name__ == '__main__':
    init_db()
    print("🚀 Starting Optiplus Backend Server...")
    print("📍 Server running at: http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)