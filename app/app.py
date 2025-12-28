from flask import Flask, jsonify, request
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import pooling
import redis
import os
import logging
import json

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask
app = Flask(__name__)

# Database connection pool
db_pool = pooling.MySQLConnectionPool(
    pool_name="app_pool",
    pool_size=5,
    host=os.getenv('DATABASE_HOST', 'mysql'),
    user=os.getenv('DATABASE_USER', 'root'),
    password=os.getenv('DATABASE_PASSWORD', 'rootpassword'),
    database=os.getenv('DATABASE_NAME', 'devops_app')
)

# Redis connection
redis_client = redis.Redis(
    host=os.getenv('REDIS_HOST', 'redis'),
    port=6379,
    decode_responses=True
)

logger.info("✅ Application initialized")

# Helper function
def get_db_connection():
    return db_pool.get_connection()

# Routes
@app.route('/')
def home():
    """Home page"""
    hostname = os.getenv('HOSTNAME', 'unknown')
    return jsonify({
        'status': 'success',
        'message': '🚀 DevOps Full Stack Application',
        'container_id': hostname[:12],  # Show which container handled request
        'endpoints': {
            '/': 'Home page',
            '/users': 'Get users (GET) or create user (POST)',
            '/health': 'Health check',
            '/stats': 'Application statistics'
        }
    })

@app.route('/users', methods=['GET'])
def get_users():
    """Get all users with caching"""
    try:
        # Check cache
        cached = redis_client.get('users')
        if cached:
            logger.info("⚡ Cache HIT")
            return jsonify({
                'status': 'success',
                'source': 'cache',
                'data': json.loads(cached)
            })
        
        # Cache miss - query database
        logger.info("💾 Cache MISS - querying database")
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, email, created_at FROM users")
        users = cursor.fetchall()
        cursor.close()
        conn.close()
        
        # Cache for 5 minutes
        redis_client.setex('users', 300, json.dumps(users, default=str))
        
        return jsonify({
            'status': 'success',
            'source': 'database',
            'count': len(users),
            'data': users
        })
        
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/users', methods=['POST'])
def create_user():
    """Create new user"""
    try:
        data = request.get_json()
        name = data.get('name')
        email = data.get('email')
        
        if not name or not email:
            return jsonify({
                'status': 'error',
                'message': 'Name and email required'
            }), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (name, email) VALUES (%s, %s)",
            (name, email)
        )
        conn.commit()
        user_id = cursor.lastrowid
        cursor.close()
        conn.close()
        
        # Clear cache
        redis_client.delete('users')
        logger.info(f"✅ User created: {name} (ID: {user_id})")
        
        return jsonify({
            'status': 'success',
            'message': 'User created',
            'user_id': user_id
        }), 201
        
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/health')
def health():
    """Health check endpoint"""
    try:
        # Check database
        conn = get_db_connection()
        conn.close()
        db_status = 'connected'
        
        # Check redis
        redis_client.ping()
        redis_status = 'connected'
        
        return jsonify({
            'status': 'healthy',
            'database': db_status,
            'redis': redis_status,
            'container_id': os.getenv('HOSTNAME', 'unknown')[:12]
        }), 200
        
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'error': str(e)
        }), 503

@app.route('/stats')
def stats():
    """Application statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM users")
        user_count = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'users_count': user_count,
            'cache_keys': redis_client.dbsize(),
            'container_id': os.getenv('HOSTNAME', 'unknown')[:12]
        })
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)