from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
import secrets

db = SQLAlchemy()
bcrypt = Bcrypt()


# --- Existing User & ApiKey models ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    api_keys = db.relationship('ApiKey', backref='user', lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)


class ApiKey(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(64), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

    @staticmethod
    def generate_key():
        return secrets.token_urlsafe(32)


# --- NEW: NewsArticle model ---
class NewsArticle(db.Model):
    __tablename__ = 'news_article'

    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(500), unique=True, nullable=False)  # ← Unique ID
    title = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text)
    source = db.Column(db.String(100), nullable=False)
    published_at = db.Column(db.String(50))  # Store as string (ISO or raw)
    language = db.Column(db.String(10), nullable=False)  # 'en' or 'ur'
    type = db.Column(db.String(20))  # 'gnews' or 'rss'
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

    def to_dict(self):
        return {
            "title": self.title,
            "description": self.description,
            "url": self.url,
            "source": self.source,
            "published_at": self.published_at,
            "language": self.language,
            "type": self.type
        }