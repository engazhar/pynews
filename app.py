# app.py
import os
from flask import Flask, request, jsonify
from models import db, bcrypt, User, ApiKey
from news_service import get_news_by_language, is_date_valid
from article_service import save_articles, get_articles_from_db
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-for-testing')

# --- 🔧 Ensure instance folder exists & set DB path ---
basedir = os.path.abspath(os.path.dirname(__file__))
instance_dir = os.path.join(basedir, 'instance')
os.makedirs(instance_dir, exist_ok=True)
database_path = os.path.join(instance_dir, 'app.db')
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{database_path}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db.init_app(app)
bcrypt.init_app(app)

# Create tables
with app.app_context():
    db.create_all()

# --- Helper: Authenticate by API Key ---
def authenticate_api_key():
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return None
    key = auth_header.replace('Bearer ', '', 1)
    api_key = ApiKey.query.filter_by(key=key).first()
    return api_key.user if api_key else None

# --- Routes ---
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({"error": "Missing fields"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username already exists"}), 400

    user = User(username=username, email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({"message": "User created successfully"}), 201

@app.route('/api-key', methods=['POST'])
def generate_api_key():
    data = request.get_json()
    user = User.query.filter_by(username=data.get('username')).first()
    if user and user.check_password(data.get('password')):
        new_key = ApiKey(key=ApiKey.generate_key(), user_id=user.id)
        db.session.add(new_key)
        db.session.commit()
        return jsonify({"api_key": new_key.key})
    return jsonify({"error": "Invalid credentials"}), 401


@app.route('/news', methods=['GET'])
def news():
    user = authenticate_api_key()
    if not user:
        return jsonify({"error": "Unauthorized..."}), 401

    lang = request.args.get('lang', 'en')
    if lang not in ['en', 'ur']:
        return jsonify({"error": "Use 'en' or 'ur'"}), 400

    query = request.args.get('q', '')
    from_date = request.args.get('from', '')

    if from_date and not is_date_valid(from_date):
        return jsonify({"error": "Invalid date. Use YYYY-MM-DD."}), 400

    # First, try to get from DB
    cached = get_articles_from_db(lang=lang, from_date=from_date, query=query)

    if cached:
        return jsonify({"total": len(cached), "articles": cached, "source": "cached"})

    # If no cache, fetch fresh
    fresh_articles = get_news_by_language(lang=lang, query=query, from_date=from_date)

    # Save to DB
    save_articles(fresh_articles)

    return jsonify({"total": len(fresh_articles), "articles": fresh_articles, "source": "fresh"})

@app.route('/', methods=['GET'])
def home():
    return jsonify({
        "message": "News API is running!",
        "endpoints": {
            "POST /register": "Create user",
            "POST /api-key": "Get API key (send username/password)",
            "GET /news": "Fetch news (use Authorization: Bearer <key>)"
        }
    })

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=True)