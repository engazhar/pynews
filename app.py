import os
from flask import Flask, request, jsonify
import trafilatura
from models import db, bcrypt, User, ApiKey, NewsArticle
from news_service import get_news_by_language, is_date_valid
from article_service import save_articles, get_articles_from_db, normalize_url
from newspaper import Article
import logging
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


# Optional: reduce newspaper logs
logging.getLogger("newspaper").setLevel(logging.WARNING)

@app.route('/article', methods=['GET'])
def get_article_content():
    user = authenticate_api_key()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    raw_url = request.args.get('url')
    if not raw_url:
        return jsonify({"error": "Missing 'url' parameter"}), 400

    url = normalize_url(raw_url)  # ← ADD THIS LINE

    saved_article = NewsArticle.query.filter_by(url=url).first()
    if not saved_article:
        return jsonify({"error": "Article not found in your feed"}), 404

    try:
        # Fetch and parse full content
        article = Article(url)
        article.download()
        article.parse()
        if not article.text:
            downloaded = trafilatura.fetch_url(url)
            # Extract clean text + metadata
            content = trafilatura.extract(
                downloaded,
                include_comments=False,
                include_tables=False,
                no_fallback=False,
                favor_precision=True  # Better for non-English
            )
            if not content:
                return jsonify({"error": "Could not extract article content"}), 500
            return jsonify({
                "title": saved_article.title,
                "text": content,
                "source_url": url,
                "language": saved_article.language,
                "publish_date": saved_article.published_at,
                "image": article.top_image  # trafilatura doesn't reliably extract images
            })
        else:
            return jsonify({
                "title": article.title,
                "text": article.text,          # Full clean article body
                "authors": article.authors,
                "publish_date": article.publish_date.isoformat() if article.publish_date else saved_article.published_at,
                "source_url": url,
                "language": saved_article.language,
                "image": article.top_image
            })
    except Exception as e:
        print(f"Article extraction failed for {url}: {e}")
        return jsonify({"error": "Could not fetch article content"}), 500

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