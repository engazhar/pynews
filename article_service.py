from models import db, NewsArticle
from urllib.parse import urlparse

from datetime import datetime

# --- NEW: URL Normalization Helper ---
def normalize_url(url):
    """Remove query parameters, fragments, and whitespace"""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    clean = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    return clean.rstrip('/')

def save_articles(articles):
    saved = []
    for art in articles:
        raw_url = art.get("url")
        if not raw_url:
            continue
        url = normalize_url(raw_url)  # ← ADD THIS

        existing = NewsArticle.query.filter_by(url=url).first()
        if existing:
            saved.append(existing)
            continue

        new_article = NewsArticle(
            url=url,  # ← use normalized URL
            title=art.get("title", "")[:500],
            description=art.get("description", ""),
            source=art.get("source", "")[:100],
            published_at=art.get("published_at", "")[:50],
            language=art.get("language", "en"),
            type=art.get("type", "rss")
        )
        db.session.add(new_article)
        saved.append(new_article)

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"DB save error: {e}")

    return saved


def get_articles_from_db(lang="en", from_date=None, query=None, limit=15):
    """Fetch articles from DB with filters"""
    q = NewsArticle.query.filter_by(language=lang)

    if from_date:
        # Simple date filter (assumes published_at is ISO-like)
        q = q.filter(NewsArticle.published_at >= from_date)

    if query:
        q = q.filter(
            NewsArticle.title.ilike(f"%{query}%") |
            NewsArticle.description.ilike(f"%{query}%")
        )

    articles = q.order_by(NewsArticle.created_at.desc()).limit(limit).all()
    return [a.to_dict() for a in articles]